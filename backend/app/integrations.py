"""Adaptadores locais persistidos em outbox e integrações reais explicitamente habilitadas."""
import json
import httpx
from fastapi import HTTPException
from sqlalchemy import select
from .config import settings
from .db import Session
from .models import Incident, Event, Proposal, Outbox, KV, PreventiveTask
from .domain import decide, enqueue
from .presentation import title, description, technical_attachment, telegram_text

async def lab_call(path, payload=None):
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        response = await client.request('GET' if payload is None else 'POST', settings.executor_url+path,
                                        headers={'X-Lab-Key': settings.executor_key}, json=payload)
        response.raise_for_status()
        return response.json()

def adf(text):
    return {'type': 'doc', 'version': 1, 'content': [{'type': 'paragraph', 'content': [{'type': 'text', 'text': text[:30000] or '(vazio)'}]}]}

def jira_workflow_state(incident):
    if incident.state == 'investigated':
        return 'completed' if incident.report.get('conclusion') == 'healthy' else 'needs_review'
    return incident.state


async def jira_move(client, key, incident):
    """Resolve a transição disponível pelo destino, sem confundir status e transição."""
    state = jira_workflow_state(incident)
    targets = json.loads(settings.jira_status_map)
    legacy = json.loads(settings.jira_transitions)
    target, explicit = targets.get(state), legacy.get(state)
    if not target and not explicit:
        return None
    issue_url = settings.jira_url+f'/rest/api/3/issue/{key}'
    current = await client.get(issue_url, params={'fields': 'status'})
    current.raise_for_status()
    status = current.json()['fields']['status']
    if target and str(status['id']) == str(target):
        return {'id': status['id'], 'name': status['name'], 'changed': False}
    available = await client.get(issue_url+'/transitions')
    available.raise_for_status()
    choices = [t for t in available.json()['transitions'] if
               (str(t['id']) == str(explicit) if explicit else str(t['to']['id']) == str(target))
               and t.get('isAvailable', True)]
    if len(choices) != 1:
        raise ValueError('Transição Jira indisponível ou ambígua para o estado atual')
    transition = choices[0]
    if target and str(transition['to']['id']) != str(target):
        raise ValueError('JIRA_TRANSITIONS e JIRA_STATUS_MAP apontam para destinos diferentes')
    # No modo legado, o destino só é conhecido após consultar as transições.
    if str(status['id']) == str(transition['to']['id']):
        return {'id': status['id'], 'name': status['name'], 'changed': False}
    moved = await client.post(issue_url+'/transitions', json={'transition': {'id': str(transition['id'])}})
    moved.raise_for_status()
    verified = await client.get(issue_url, params={'fields': 'status'})
    verified.raise_for_status()
    status = verified.json()['fields']['status']
    if str(status['id']) != str(transition['to']['id']):
        raise ValueError('Jira ainda não confirmou o status de destino; reconciliar antes de repetir')
    return {'id': status['id'], 'name': status['name'], 'changed': True}


async def jira_sync(incident_id, task_id=None):
    with Session() as session:
        incident = session.get(Incident, incident_id)
        task = session.get(PreventiveTask, task_id) if task_id else None
        key = task.jira_key if task else incident.jira_key
        if settings.jira_mode == 'local':
            key = key or ('LOCAL-TASK-' if task else 'LOCAL-') + (task.id[:8] if task else incident_id[:8])
        else:
            if settings.jira_mode != 'cloud' or not settings.external_writes:
                raise ValueError('Jira Cloud requer ALLOW_EXTERNAL_WRITES=true')
            if not all([settings.jira_url.startswith('https://'), settings.jira_email, settings.jira_token, settings.jira_project]):
                raise ValueError('Configuração Jira incompleta')
            timeline = [{'kind': e.kind, 'at': e.at, 'payload': e.payload} for e in session.scalars(select(Event).where(Event.incident_id == incident_id).order_by(Event.at))]
            proposals = [{'spec': p.spec, 'state': p.state, 'result': p.result} for p in session.scalars(select(Proposal).where(Proposal.incident_id == incident_id).order_by(Proposal.created_at, Proposal.id))]
            filename, attachment = technical_attachment(incident, timeline, proposals)
            document = (adf(task.description + '\nIncidente original: ' + (incident.jira_key or incident_id))
                        if task else description(incident, timeline, proposals, filename))
            label = 'traceroot-' + (task.id if task else incident_id)
            async with httpx.AsyncClient(timeout=15, auth=(settings.jira_email, settings.jira_token), trust_env=False) as client:
                # Reconciliação por marcador estável antes de criar: inclusive após resposta perdida.
                if not key:
                    found = await client.post(settings.jira_url+'/rest/api/3/search/jql', json={
                        'jql': f'project = "{settings.jira_project}" AND labels = "{label}"', 'maxResults': 2, 'fields': ['key']})
                    found.raise_for_status()
                    issues = found.json().get('issues', [])
                    if len(issues) > 1:
                        raise ValueError('Tickets duplicados no Jira; reconciliação manual necessária')
                    key = issues[0]['key'] if issues else None
                    ambiguous = session.scalar(select(Outbox.id).where(Outbox.incident_id == incident_id, Outbox.channel == 'jira', Outbox.state == 'ambiguous').limit(1))
                    if not key and ambiguous:
                        raise ValueError('Envio Jira anterior ambíguo; reconciliar antes de criar ticket')
                fields = {'summary': task.summary if task else title(incident),
                          'description': document}
                if key:
                    response = await client.put(settings.jira_url+'/rest/api/3/issue/'+key, json={'fields': fields})
                else:
                    fields.update({'project': {'key': settings.jira_project}, 'issuetype': {'name': settings.jira_issue_type}, 'labels': [label]})
                    response = await client.post(settings.jira_url+'/rest/api/3/issue', json={'fields': fields})
                response.raise_for_status()
                if not key:
                    key = response.json()['key']
                # Guardar o ticket antes do upload: falha de anexo não perde o mapeamento.
                if task:
                    task.jira_key = key
                else:
                    incident.jira_key = key
                session.commit()
                if not task:
                    metadata = await client.get(settings.jira_url+f'/rest/api/3/issue/{key}', params={'fields': 'attachment'})
                    metadata.raise_for_status()
                    existing = metadata.json().get('fields', {}).get('attachment', [])
                    if not any(a.get('filename') == filename for a in existing):
                        uploaded = await client.post(settings.jira_url+f'/rest/api/3/issue/{key}/attachments',
                            headers={'X-Atlassian-Token': 'no-check'},
                            files={'file': (filename, attachment, 'text/plain; charset=utf-8')})
                        uploaded.raise_for_status()
                if not task:
                    # Consultar o estado mais recente depois das chamadas de rede.
                    session.refresh(incident)
                    jira_status = await jira_move(client, key, incident)
        # Persistir o mapeamento no mesmo ciclo; envio incerto fica ambíguo na outbox.
        if task:
            task.jira_key = key
        else:
            incident.jira_key = key
        session.commit()
        return {'key': key, 'mode': settings.jira_mode,
                'status': jira_status if settings.jira_mode == 'cloud' and not task else None}

async def telegram_call(method, data):
    if not settings.external_writes or not settings.telegram_token or settings.telegram_mode != 'real':
        raise ValueError('Telegram real requer modo, token e autorização explícita')
    async with httpx.AsyncClient(timeout=35, trust_env=False) as client:
        response = await client.post('https://api.telegram.org/bot'+settings.telegram_token+'/'+method, json=data)
        response.raise_for_status()
        body = response.json()
        if not body.get('ok'):
            raise ValueError('Telegram recusou a operação')
        return body['result']

async def telegram_send(payload):
    if settings.telegram_mode == 'local':
        return {'mode': 'local', 'notice': 'SIMULADO: nenhuma mensagem enviada', 'message': payload}
    text = telegram_text(payload)
    pid = payload.get('proposal_id')
    rows = []
    if payload.get('spec') and payload.get('event') != 'details':
        rows.append([{'text': '✅ Aprovar e executar', 'callback_data': 'a:'+pid},
                     {'text': '⛔ Rejeitar', 'callback_data': 'r:'+pid}])
    if pid and payload.get('event') != 'details':
        rows.append([{'text': '🔎 Detalhes técnicos', 'callback_data': 'd:'+pid}])
    body = {'chat_id': settings.telegram_chat, 'text': text, 'parse_mode': 'HTML',
            'link_preview_options': {'is_disabled': True}}
    if rows:
        body['reply_markup'] = {'inline_keyboard': rows}
    return await telegram_call('sendMessage', body)

async def poll_telegram():
    with Session() as session:
        cursor = session.get(KV, 'telegram_offset')
        offset = cursor.value['offset'] if cursor else 0
    updates = await telegram_call('getUpdates', {'offset': offset, 'timeout': 25, 'allowed_updates': ['callback_query']})
    for item in updates:
        callback = item.get('callback_query', {})
        try:
            user = str(callback.get('from', {}).get('id', ''))
            chat = str(callback.get('message', {}).get('chat', {}).get('id', ''))
            if user != settings.telegram_user or chat != settings.telegram_chat:
                message = 'Usuário/chat não autorizado'
            else:
                command, pid = callback.get('data', '').split(':', 1)
                with Session() as session:
                    proposal = session.get(Proposal, pid)
                if not proposal:
                    message = 'Proposta não encontrada'
                elif command == 'd':
                    with Session.begin() as session:
                        enqueue(session, proposal.incident_id, 'telegram', 'details:'+str(item['update_id']), {
                            'incident_id': proposal.incident_id, 'proposal_id': proposal.id, 'event': 'details',
                            'spec': proposal.spec, 'state': proposal.state, 'version': proposal.version,
                            'execution': proposal.result.get('execution', {}), 'result': proposal.result,
                            'metrics': proposal.baseline,
                            'evidence': [e['id'] for e in session.get(Incident, proposal.incident_id).bundle]})
                    message = 'Detalhes solicitados. Você receberá uma mensagem nesta conversa.'
                elif command in ('a', 'r'):
                    result = decide(pid, proposal.version, 'approve' if command == 'a' else 'reject', user, chat)
                    message = ('Esta proposta já foi processada. Consulte Detalhes.' if result.get('duplicate')
                               else 'Aprovação registrada. Enviaremos as próximas etapas.' if command == 'a'
                               else 'Rejeição registrada. Nenhuma ação autorizada.')
                else:
                    message = 'Comando desconhecido'
        except HTTPException as exc:
            message = str(exc.detail)
        except Exception as exc:
            # Nunca logar URL com token ou conteúdo de credenciais.
            message = 'Não executado: '+type(exc).__name__
        if callback.get('id'):
            try:
                await telegram_call('answerCallbackQuery', {'callback_query_id': callback['id'], 'text': message[:190], 'show_alert': True})
            except (httpx.HTTPError, ValueError):
                # Um callback antigo pode expirar no Telegram. A decisão e os
                # detalhes já estão persistidos: avançar o cursor evita travar a fila.
                pass
        with Session.begin() as session:
            cursor = session.get(KV, 'telegram_offset')
            if cursor:
                cursor.value = {'offset': item['update_id']+1}
            else:
                session.add(KV(key='telegram_offset', value={'offset': item['update_id']+1}))
