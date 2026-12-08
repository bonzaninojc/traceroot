import asyncio
from datetime import datetime, timedelta, timezone
import json
import logging
from sqlalchemy import select, update
from .config import settings
from .db import Session
from .domain import ACTIVE, add_incident, event, enqueue, make_proposal, refresh_postmortem
from .integrations import lab_call, jira_sync, telegram_send, poll_telegram
from .investigation import investigate
from .presentation import title as incident_title
from .models import Incident, Job, Proposal, Outbox, Event, KV, now
from .schemas import Investigation
from .tools import Tools, read_json

log = logging.getLogger('traceroot.worker')

def record(incident_id, kind, payload):
    with Session.begin() as session:
        payload = dict(payload)
        data = payload.pop('data', None)
        if kind == 'evidence' and data:
            incident = session.get(Incident, incident_id)
            incident.bundle = [*incident.bundle, data]
        event(session, incident_id, kind, payload)

def recovery(baseline, observed, routing_ok):
    before = baseline.get('services', {}).get('orders', {})
    after = observed.get('services', {}).get('orders', {})
    if (not routing_ok or observed.get('missing') or (after.get('requests') or 0) < settings.min_requests
            or after.get('error_rate') is None or after.get('p95') is None):
        return 'inconclusive'
    if after['error_rate'] <= settings.recovery_error_rate and after['p95'] <= settings.recovery_p95:
        return 'recovered'
    if after['error_rate'] > (before.get('error_rate') or 0)+.1 or (
            before.get('p95') and after['p95'] > before['p95']*1.5):
        return 'worsened'
    return 'no_improvement'

async def run_job():
    with Session.begin() as session:
        job = session.scalar(select(Job).where(Job.state == 'queued').order_by(Job.created_at).with_for_update(skip_locked=True).limit(1))
        if not job:
            return
        job.state, job.started_at = 'running', now()
        job_id, incident_id = job.id, job.incident_id
        incident = session.get(Incident, incident_id)
        incident.state = 'investigating'
        request = Investigation.model_validate(incident.request)
        event(session, incident_id, 'investigation_started', {'mode': request.mode})
        enqueue(session, incident_id, 'jira', 'investigating:'+job_id, {'incident_id': incident_id})
    try:
        # Refletir In Progress antes da inferência, que pode durar minutos.
        await deliver_one(dedupe='investigating:'+job_id)
        result = await investigate(request, incident_id, lambda kind, payload: record(incident_id, kind, payload))
        with Session.begin() as session:
            incident = session.get(Incident, incident_id)
            incident.report, incident.bundle, incident.usage = result['report'], result['evidence'], result['usage']
            incident.updated_at, incident.error = now(), None
            incident.title = incident_title(incident)
            session.get(Job, job_id).state = 'done'
            incident.state = 'investigated'
            event(session, incident_id, 'report_validated', {'usage': result['usage']})
            if result['report']['suggested_action'] == 'switch_provider':
                make_proposal(session, incident, result['metrics'])
            else:
                created = session.scalar(select(Event).where(Event.incident_id == incident_id, Event.kind == 'created').order_by(Event.id).limit(1))
                enqueue(session, incident_id, 'telegram', 'report-notice:'+job_id, {
                    'incident_id': incident_id, 'service': incident.service, 'report': incident.report,
                    'origin': created.payload.get('origin', 'manual') if created else 'manual'})
            enqueue(session, incident_id, 'jira', 'report:'+job_id, {'incident_id': incident_id})
            session.flush()
            refresh_postmortem(session, incident)
    except Exception as exc:
        with Session.begin() as session:
            incident = session.get(Incident, incident_id)
            reason = str(exc)[:200] if type(exc) is ValueError else 'investigação não concluída; verifique Ollama e sinais'
            incident.state, incident.error, incident.updated_at = 'failed', type(exc).__name__ + ': ' + reason, now()
            session.get(Job, job_id).state = 'failed'
            event(session, incident_id, 'investigation_failed', {'error': incident.error})
            enqueue(session, incident_id, 'jira', 'failed:'+job_id, {'incident_id': incident_id})

def execution_block(spec, metrics, timestamp):
    orders = metrics.get('services', {}).get('orders', {})
    code, reason = None, None
    if timestamp > spec['expires_at']:
        code, reason = 'expired', 'A validade da proposta terminou antes da execução. Crie uma nova proposta e aprove a nova versão.'
    elif spec['parameters']['target'] == 'alternate':
        if metrics.get('missing'):
            code, reason = 'metrics_unavailable', 'Não foi possível consultar todas as métricas necessárias. Verifique os sinais antes de criar outra proposta.'
        elif orders.get('requests') is None or (orders.get('requests') or 0) < 3:
            code, reason = 'insufficient_requests', 'Tráfego insuficiente no último minuto para revalidar a falha. Gere tráfego no Laboratório, aguarde novas métricas e crie uma nova proposta para aprovação.'
        elif orders.get('error_rate') is None:
            code, reason = 'metrics_unavailable', 'A taxa de erros atual está indisponível. Aguarde novas métricas e revise os sinais.'
        elif orders['error_rate'] <= .2:
            code, reason = 'degradation_not_present', 'As métricas atuais não sustentam mais a degradação (erros acima de 20%). Nenhuma troca foi executada; revise o incidente.'
    if code:
        return {'state': 'not_applicable', 'reason_code': code, 'reason': reason, 'metrics': metrics}
    return None

async def execute_one():
    with Session.begin() as session:
        proposal = session.scalar(select(Proposal).where(Proposal.state == 'executing', Proposal.execution_started.is_(None)).with_for_update(skip_locked=True).limit(1))
        if not proposal:
            return
        proposal.execution_started = now()
        pid, iid, spec = proposal.id, proposal.incident_id, proposal.spec
        event(session, iid, 'execution_started', {'proposal_id': pid, 'version': proposal.version})
    try:
        end = datetime.now(timezone.utc)
        fresh = await Tools(Investigation(start=end-timedelta(seconds=60), end=end)).metric_snapshot()
        blocked = execution_block(spec, fresh, now())
        if blocked:
            result = blocked
        else:
            # Revalidar também a rota no serviço de execução antes da escrita.
            result = await lab_call('/actions/switch-provider', {'proposal_id': pid, **spec['parameters']})
            with Session.begin() as session:
                session.get(Proposal, pid).baseline = fresh
    except Exception as exc:
        result = {'state': 'unknown', 'error': type(exc).__name__}
    with Session.begin() as session:
        proposal, incident = session.get(Proposal, pid), session.get(Incident, iid)
        proposal.result = {'execution': result}
        if result.get('state') == 'executed':
            proposal.state, incident.state = 'observing', 'observing'
            proposal.observe_until = now()+spec['observation_seconds']
        else:
            proposal.state, incident.state = ('not_applicable' if result.get('state') == 'not_applicable' else 'unknown'), 'needs_review'
        event(session, iid, 'execution_result', {'proposal_id': pid, **result})
        incident.updated_at = now()
        refresh_postmortem(session, incident)
        enqueue(session, iid, 'telegram', 'execution-notice:'+pid, {
            'incident_id': iid, 'proposal_id': pid, 'event': 'execution', 'execution': result,
            'observation_seconds': spec['observation_seconds']})
        enqueue(session, iid, 'jira', 'execution:'+pid, {'incident_id': iid})

async def observe_one():
    with Session() as session:
        proposal = session.scalar(select(Proposal).where(Proposal.state == 'observing', Proposal.observe_until <= now()).limit(1))
        if not proposal:
            return
        pid, iid, spec, baseline = proposal.id, proposal.incident_id, proposal.spec, proposal.baseline
    end = datetime.now(timezone.utc)
    tools = Tools(Investigation(start=end-timedelta(seconds=60), end=end))
    observed = await tools.metric_snapshot()
    try:
        route = await lab_call('/routing')
        routing_ok = route.get('provider') == spec['parameters']['target'] and route.get('lastOperation') == pid
    except Exception:
        route, routing_ok = {}, False
    outcome = recovery(baseline, observed, routing_ok)
    with Session.begin() as session:
        proposal, incident = session.get(Proposal, pid), session.get(Incident, iid)
        if proposal.state != 'observing':
            return
        proposal.state = 'done'
        proposal.result = {**proposal.result, 'classification': outcome, 'after': observed,
                           'routing': route, 'causality': 'Recovery does not confirm root cause'}
        incident.state = 'recovered' if outcome == 'recovered' else 'needs_review'
        incident.updated_at = now()
        event(session, iid, 'recovery_observed', {'proposal_id': pid, 'classification': outcome, 'metrics': observed})
        refresh_postmortem(session, incident)
        enqueue(session, iid, 'jira', 'outcome:'+pid, {'incident_id': iid})
        enqueue(session, iid, 'telegram', 'telegram-outcome:'+pid, {'incident_id': iid, 'proposal_id': pid, 'result': proposal.result})

async def deliver_one(dedupe=None):
    with Session.begin() as session:
        query = select(Outbox).where(Outbox.state == 'pending')
        if dedupe:
            query = query.where(Outbox.dedupe == dedupe)
        message = session.scalar(query.order_by(Outbox.id).with_for_update(skip_locked=True).limit(1))
        if not message:
            return
        message.state, message.attempts = 'sending', message.attempts+1
        mid, channel, payload, iid = message.id, message.channel, message.payload, message.incident_id
    try:
        result = await (telegram_send(payload) if channel == 'telegram' else jira_sync(iid, payload.get('task_id')))
        with Session.begin() as session:
            message = session.get(Outbox, mid)
            message.state, message.error = 'sent', None
            event(session, iid, 'integration_delivered', {'status': result.get('status') if isinstance(result, dict) else None, 'channel': channel, 'mode': settings.telegram_mode if channel == 'telegram' else settings.jira_mode, 'reference': (result.get('key') or result.get('message_id')) if isinstance(result, dict) else None})
    except Exception as exc:
        with Session.begin() as session:
            message = session.get(Outbox, mid)
            # Rede pode ter aceitado uma escrita antes de perdermos a resposta. Não repetir.
            status = getattr(getattr(exc, 'response', None), 'status_code', None)
            error = type(exc).__name__ + (f' (HTTP {status})' if status else '')
            message.state, message.error = 'ambiguous', error
            event(session, iid, 'integration_failed', {'channel': channel, 'error': error, 'requires_reconciliation': True})

async def detector():
    if not settings.detector_enabled:
        return
    body = await read_json(settings.prometheus_url+'/api/v1/alerts')
    firing = any(a['labels'].get('alertname') == 'OrdersHighErrorRate' and a['state'] == 'firing' for a in body['data']['alerts'])
    with Session.begin() as session:
        marker = session.get(KV, 'detector_episode', with_for_update=True)
        previous = marker.value if marker else {}
        was_firing = previous.get('active', False)
        # O episódio só é consumido após criar o incidente. Revisões antigas não
        # bloqueiam novos alertas; uma operação em curso adia a detecção, sem perdê-la.
        handled = previous.get('handled', was_firing) if was_firing else False
        existing = session.scalar(select(Incident.id).where(Incident.service == 'orders',
            Incident.state.in_(['queued', 'investigating', 'awaiting_approval', 'executing', 'observing'])).limit(1))
        iid = previous.get('incident_id') if was_firing else None
        if firing and not handled and not existing:
            end = datetime.now(timezone.utc)
            iid = add_incident(session, Investigation(start=end-timedelta(seconds=180), end=end, mode='tools'), origin='prometheus-rule')
            handled = True
        value = {'active': firing, 'handled': handled if firing else False,
                 'incident_id': iid, 'blocked_by': existing if firing and not handled else None,
                 'checked_at': now(), 'error': None}
        if marker:
            marker.value = value
        else:
            session.add(KV(key='detector_episode', value=value))

def expire_and_recover():
    with Session.begin() as session:
        for proposal in session.scalars(select(Proposal).where(Proposal.state == 'pending', Proposal.expires_at < now())):
            proposal.state = 'expired'
            incident = session.get(Incident, proposal.incident_id)
            if incident.state == 'awaiting_approval':
                incident.state = 'needs_review'
            event(session, incident.id, 'proposal_expired', {'proposal_id': proposal.id})
            enqueue(session, incident.id, 'jira', 'expired-jira:'+proposal.id, {'incident_id': incident.id})

def startup_reconcile():
    # Um só processo worker é suportado. Restart nunca reexecuta ação incerta.
    with Session.begin() as session:
        for job in session.scalars(select(Job).where(Job.state == 'running')):
            job.state = 'failed'
            incident = session.get(Incident, job.incident_id)
            incident.state, incident.error = 'failed', 'Restart interrompeu investigação; reexecute explicitamente'
        for proposal in session.scalars(select(Proposal).where(Proposal.state == 'executing', Proposal.execution_started.is_not(None))):
            proposal.state = 'unknown'
            session.get(Incident, proposal.incident_id).state = 'needs_review'
        for item in session.scalars(select(Outbox).where(Outbox.state == 'sending')):
            item.state, item.error = 'ambiguous', 'Restart durante envio; reconciliar manualmente'

async def workflow_loop(stop):
    while not stop.is_set():
        try:
            await execute_one()
            await observe_one()
            expire_and_recover()
            # Entregar abertura (Telegram + Jira) antes de entrar na inferência.
            for _ in range(3):
                await deliver_one()
            await run_job()
        except Exception as exc:
            log.error('workflow_iteration_failed category=%s', type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=1)
        except TimeoutError:
            pass

async def detector_loop(stop):
    while not stop.is_set():
        try:
            await detector()
        except Exception as exc:
            log.warning('detector_unavailable category=%s', type(exc).__name__)
            with Session.begin() as session:
                marker = session.get(KV, 'detector_episode')
                value = {**(marker.value if marker else {}), 'error': type(exc).__name__, 'attempted_at': now()}
                if marker:
                    marker.value = value
                else:
                    session.add(KV(key='detector_episode', value=value))
        try:
            await asyncio.wait_for(stop.wait(), timeout=10)
        except TimeoutError:
            pass

async def telegram_loop(stop):
    while not stop.is_set():
        if settings.telegram_mode == 'real' and settings.external_writes:
            try:
                await poll_telegram()
            except Exception as exc:
                log.warning('telegram_poll_failed category=%s', type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=2)
        except TimeoutError:
            pass
