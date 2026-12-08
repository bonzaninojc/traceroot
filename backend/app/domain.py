"""Transações de incidentes e propostas. Conteúdo aprovado nunca é editado."""
import hashlib
import json
import uuid
from fastapi import HTTPException
from sqlalchemy import select, update
from .config import settings
from .db import Session
from .models import Incident, Event, Proposal, Job, Outbox, now
from .schemas import Investigation

ACTIVE = ['queued', 'investigating', 'awaiting_approval', 'executing', 'observing', 'needs_review']

def event(session, incident_id, kind, payload=None):
    session.add(Event(incident_id=incident_id, kind=kind, payload=payload or {}))

def enqueue(session, incident_id, channel, dedupe, payload):
    if not session.scalar(select(Outbox.id).where(Outbox.dedupe == dedupe)):
        session.add(Outbox(incident_id=incident_id, channel=channel, dedupe=dedupe, payload=payload))

def add_incident(session, request: Investigation, origin='manual'):
    """Criação e marcador do detector podem compartilhar a mesma transação."""
    incident_id = uuid.uuid4().hex
    session.add(Incident(id=incident_id, service=request.service, title=f'Degradação em {request.service}',
                         request=request.model_dump(mode='json')))
    session.flush()
    session.add(Job(id=uuid.uuid4().hex, incident_id=incident_id, mode=request.mode))
    event(session, incident_id, 'created', {'origin': origin, 'window': request.model_dump(mode='json')})
    if origin == 'prometheus-rule':
        enqueue(session, incident_id, 'telegram', 'detected:'+incident_id,
                {'incident_id': incident_id, 'service': request.service, 'event': 'detected', 'origin': origin})
    enqueue(session, incident_id, 'jira', 'created-jira:'+incident_id, {'incident_id': incident_id})
    return incident_id

def create_incident(request: Investigation, origin='manual'):
    with Session.begin() as session:
        return add_incident(session, request, origin)


def make_proposal(session, incident: Incident, baseline: dict, target='alternate'):
    for old in session.scalars(select(Proposal).where(Proposal.incident_id == incident.id, Proposal.state == 'pending')):
        old.state = 'superseded'
    proposal_id = uuid.uuid4().hex
    expiry = now()+settings.approval_ttl
    expected = 'primary' if target == 'alternate' else 'alternate'
    spec = {'action': 'switch_provider', 'scope': 'local-lab', 'target_service': 'payments',
            'parameters': {'expected': expected, 'target': target}, 'incident_id': incident.id,
            'proposal_id': proposal_id, 'expires_at': expiry,
            'preconditions': ['Incidente atual aguardando aprovação', f'Rota atual = {expected}', 'Operação ainda não executada', 'Para alternate: métricas atuais com amostras suficientes e erro >20%'],
            'expected_effect': 'Reduzir erros e latência de pedidos' if target == 'alternate' else 'Restaurar rota original; pode reintroduzir falha',
            'rollback': f'Nova proposta aprovada de troca de {target} para {expected}',
            'observation_seconds': settings.observe_seconds}
    version = hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    proposal = Proposal(id=proposal_id, incident_id=incident.id, version=version, spec=spec, expires_at=expiry, baseline=baseline)
    session.add(proposal)
    incident.state = 'awaiting_approval'
    event(session, incident.id, 'proposal_created', {'proposal_id': proposal_id, 'version': version, 'spec': spec})
    report = incident.report
    payload = {'proposal_id': proposal_id, 'version': version, 'incident_id': incident.id,
               'impact': report.get('impact', ''), 'hypothesis': report.get('hypotheses', [])[:1],
               'evidence': [e['id'] for e in incident.bundle], 'metrics': baseline, 'spec': spec}
    enqueue(session, incident.id, 'telegram', 'proposal:'+proposal_id, payload)
    enqueue(session, incident.id, 'jira', 'proposal-jira:'+proposal_id, {'incident_id': incident.id})
    return proposal

def decide(proposal_id, version, decision, user, chat):
    if user != settings.telegram_user or chat != settings.telegram_chat:
        raise HTTPException(403, 'Usuário ou chat não autorizado')
    with Session.begin() as session:
        proposal = session.get(Proposal, proposal_id)
        if not proposal:
            raise HTTPException(404, 'Proposta não encontrada')
        if proposal.version != version:
            raise HTTPException(409, 'Versão da proposta mudou')
        # Sempre bloquear o incidente antes da proposta: mesma ordem de retry/propose.
        incident = session.get(Incident, proposal.incident_id, with_for_update=True)
        session.refresh(proposal)
        if proposal.state != 'pending':
            return {'state': proposal.state, 'duplicate': True}
        if proposal.expires_at < now():
            # Persistido pelo sweeper; este clique nunca autoriza execução.
            raise HTTPException(410, 'Proposta expirada')
        if incident.state != 'awaiting_approval':
            # SQLite não implementa FOR UPDATE. Releitura reconhece commit concorrente.
            session.refresh(proposal)
            if proposal.state != 'pending':
                return {'state': proposal.state, 'duplicate': True}
            raise HTTPException(409, 'Estado do incidente não permite aprovação')
        state = 'executing' if decision == 'approve' else 'rejected'
        changed = session.execute(update(Proposal).where(Proposal.id == proposal_id,
                                  Proposal.state == 'pending', Proposal.version == version,
                                  Proposal.expires_at >= now(),
                                  Proposal.incident_id.in_(select(Incident.id).where(Incident.state == 'awaiting_approval'))).values(state=state)).rowcount
        if changed != 1:
            return {'state': 'already_processed', 'duplicate': True}
        incident.state = state if decision == 'approve' else 'needs_review'
        incident.updated_at = now()
        event(session, incident.id, 'approval' if decision == 'approve' else 'rejection',
              {'proposal_id': proposal_id, 'version': version, 'user': user, 'chat': chat})
        enqueue(session, incident.id, 'jira', f'decision:{proposal_id}', {'incident_id': incident.id})
        enqueue(session, incident.id, 'telegram', f'decision-notice:{proposal_id}', {
            'incident_id': incident.id, 'proposal_id': proposal_id, 'event': 'decision',
            'decision': decision, 'parameters': proposal.spec['parameters'], 'version': proposal.version})
        return {'state': state, 'duplicate': False}

def postmortem(incident, events, proposals):
    report = incident.report
    rows = ['# Rascunho de post-mortem — revisão humana necessária', '', f'Incidente: {incident.id}',
            '', '## Resumo e impacto observado', report.get('summary', ''), report.get('impact', ''), '', '## Cronologia (UTC)']
    from datetime import datetime, timezone
    rows += [f'- {datetime.fromtimestamp(e.at, timezone.utc).isoformat()} — {e.kind}' for e in events]
    rows += ['', '## Evidências observadas'] + [f"- {e['id']} — {e['kind']} — {e['source']}" for e in incident.bundle]
    rows += ['', '## Hipóteses e interpretações (não são causas confirmadas)']
    rows += [f"- {h['component']}: {h['statement']} — {h['status']}; suporte: {', '.join(h['support'])}" for h in report.get('hypotheses', [])]
    rows += ['', '## Ação e resultado'] + [f'- {p.id}: {p.state}; {json.dumps(p.result, ensure_ascii=False)}' for p in proposals]
    rows += ['', '## Lacunas'] + ['- '+x for x in report.get('missing_data', [])]
    rows += ['', '## Sugestões de prevenção (revisar antes de publicar)',
             '- Avaliar timeout e isolamento da dependência com teste de carga.',
             '- Revisar cobertura de sinais e procedimento de recuperação.',
             '', 'Recuperação após ação não confirma causa raiz. Correlação temporal com deploy não prova causalidade.']
    return '\n'.join(rows)


def refresh_postmortem(session, incident):
    events = session.scalars(select(Event).where(Event.incident_id == incident.id).order_by(Event.at)).all()
    proposals = session.scalars(select(Proposal).where(Proposal.incident_id == incident.id)).all()
    draft = postmortem(incident, events, proposals)
    if any(e.kind == 'postmortem_edited' for e in events):
        event(session, incident.id, 'postmortem_update_available', {'draft': draft, 'notice': 'Edição humana preservada; revisar nova cronologia'})
    else:
        incident.postmortem = draft
