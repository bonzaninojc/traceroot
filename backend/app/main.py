import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hmac
import uuid
from fastapi import FastAPI, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
import httpx
from sqlalchemy import select, text
from .config import settings
from .db import Session
from .domain import create_incident, decide, event, enqueue, make_proposal, postmortem
from .integrations import lab_call
from .models import Incident, Proposal, Event, Job, Outbox, Deploy, PreventiveTask, KV, now
from .schemas import Investigation, Decision, DeployInput, PostmortemInput, TaskInput, LabCommand, TrafficInput, ReplayInput
from .tools import DEPENDENCIES, Tools, read_json
from .worker import startup_reconcile, workflow_loop, detector_loop, telegram_loop

@asynccontextmanager
async def lifespan(app):
    startup_reconcile()
    stop = asyncio.Event()
    tasks = [asyncio.create_task(fn(stop)) for fn in (workflow_loop, detector_loop, telegram_loop)]
    yield
    stop.set()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

app = FastAPI(title='TraceRoot', version='0.2.0', lifespan=lifespan)

def authorize(x_traceroot_key: str = Header(default='')):
    if not hmac.compare_digest(settings.api_key, x_traceroot_key):
        raise HTTPException(403, 'Chave local inválida')

@app.exception_handler(httpx.HTTPError)
async def upstream_error(request, exc):
    return JSONResponse(status_code=503, content={'detail': 'Dependência indisponível: '+type(exc).__name__})

@app.get('/api/health')
def health():
    with Session() as session:
        session.execute(text('SELECT 1'))
    return {'status': 'ok'}

@app.get('/api/config')
async def config():
    try:
        tags = await read_json(settings.ollama_url+'/api/tags', timeout=3)
        model = next((m for m in tags.get('models', []) if m['name'] == settings.ollama_model), None)
        ollama = {'reachable': True, 'model_available': bool(model), 'digest': model.get('digest') if model else None}
    except Exception:
        ollama = {'reachable': False, 'model_available': False}
    return {'llm': settings.llm_mode, 'model': settings.ollama_model, 'ollama': ollama,
            'jira': settings.jira_mode, 'telegram': settings.telegram_mode, 'external_writes': settings.external_writes,
            'dependencies': DEPENDENCIES, 'observation_seconds': settings.observe_seconds}

@app.get('/api/incidents')
def incidents(q: str = Query(default='', max_length=100), service: str = Query(default='', pattern='^(orders|payments|provider)?$')):
    with Session() as session:
        query = select(Incident)
        if q:
            query = query.where(Incident.title.ilike('%'+q+'%'))
        if service:
            query = query.where(Incident.service == service)
        return [{'id': i.id, 'title': i.title, 'service': i.service, 'state': i.state,
                 'created_at': i.created_at, 'jira_key': i.jira_key, 'llm': i.usage.get('provider'),
                 'error': i.error} for i in session.scalars(query.order_by(Incident.created_at.desc()).limit(100))]

@app.post('/api/incidents', status_code=202, dependencies=[Depends(authorize)])
def investigate(request: Investigation):
    return {'id': create_incident(request), 'state': 'queued'}

def serialize_proposal(p):
    return {'id': p.id, 'version': p.version, 'state': p.state, 'spec': p.spec,
            'expires_at': p.expires_at, 'created_at': p.created_at, 'result': p.result,
            'observe_until': p.observe_until}

@app.get('/api/incidents/{incident_id}')
def detail(incident_id: str):
    with Session() as session:
        i = session.get(Incident, incident_id)
        if not i:
            raise HTTPException(404, 'Incidente não encontrado')
        return {'id': i.id, 'title': i.title, 'service': i.service, 'state': i.state, 'request': i.request,
                'created_at': i.created_at, 'report': i.report, 'evidence': i.bundle, 'usage': i.usage,
                'postmortem': i.postmortem, 'jira_key': i.jira_key, 'error': i.error,
                'events': [{'id': e.id, 'kind': e.kind, 'at': e.at, 'payload': e.payload} for e in session.scalars(select(Event).where(Event.incident_id == i.id).order_by(Event.at).limit(300))],
                'proposals': [serialize_proposal(p) for p in session.scalars(select(Proposal).where(Proposal.incident_id == i.id).order_by(Proposal.created_at.desc()))],
                'tasks': [{'id': t.id, 'summary': t.summary, 'jira_key': t.jira_key} for t in session.scalars(select(PreventiveTask).where(PreventiveTask.incident_id == i.id))]}

@app.post('/api/incidents/{incident_id}/retry', status_code=202, dependencies=[Depends(authorize)])
def retry(incident_id: str, request: Investigation):
    with Session.begin() as session:
        incident = session.get(Incident, incident_id, with_for_update=True)
        if not incident:
            raise HTTPException(404)
        if incident.state in ('queued', 'investigating', 'executing', 'observing'):
            raise HTTPException(409, 'Operação em andamento')
        if request.service != incident.service:
            raise HTTPException(409, 'Reinvestigação deve manter o serviço do incidente')
        for p in session.scalars(select(Proposal).where(Proposal.incident_id == incident_id, Proposal.state == 'pending')):
            p.state = 'superseded'
        incident.request, incident.state, incident.error = request.model_dump(mode='json'), 'queued', None
        incident.report, incident.bundle, incident.usage = {}, [], {}
        session.add(Job(id=uuid.uuid4().hex, incident_id=incident_id, mode=request.mode))
        event(session, incident_id, 'retry_requested')
    return {'state': 'queued'}

@app.get('/api/incidents/{incident_id}/snapshot')
def snapshot(incident_id: str):
    item = detail(incident_id)
    return {'version': 1, 'request': item['request'], 'evidence': item['evidence'],
            'origin': 'live-export', 'warning': 'Replay does not execute actions or reproduce live collection'}

@app.post('/api/incidents/{incident_id}/proposals', dependencies=[Depends(authorize)])
async def propose(incident_id: str, target: str = Query(default='alternate', pattern='^(primary|alternate)$')):
    route = await lab_call('/routing')
    expected = 'primary' if target == 'alternate' else 'alternate'
    if route['provider'] != expected:
        raise HTTPException(409, 'Ação não aplicável à rota atual')
    end = datetime.now(timezone.utc)
    baseline = await Tools(Investigation(start=end-timedelta(seconds=60), end=end)).metric_snapshot()
    with Session.begin() as session:
        incident = session.get(Incident, incident_id, with_for_update=True)
        if not incident:
            raise HTTPException(404)
        if incident.state in ('queued', 'investigating', 'executing', 'observing'):
            raise HTTPException(409, 'Operação em andamento')
        if target == 'alternate' and incident.report.get('suggested_action') != 'switch_provider':
            raise HTTPException(409, 'Relatório não recomenda esta ação')
        if target == 'primary' and not session.scalar(select(Proposal.id).where(Proposal.incident_id == incident_id, Proposal.state == 'done')):
            raise HTTPException(409, 'Nenhuma execução concluída para reverter')
        proposal = make_proposal(session, incident, baseline, target)
        session.flush()
        return serialize_proposal(proposal)

@app.post('/api/proposals/{proposal_id}/decision', dependencies=[Depends(authorize)])
def decision(proposal_id: str, body: Decision):
    if settings.telegram_mode != 'local':
        raise HTTPException(409, 'Aprovação configurada para Telegram real; use os botões no chat autorizado')
    return decide(proposal_id, body.version, body.decision, settings.telegram_user, settings.telegram_chat)

@app.get('/api/messages')
def messages():
    with Session() as session:
        return [{'id': m.id, 'incident_id': m.incident_id, 'channel': m.channel, 'state': m.state,
                 'payload': m.payload, 'error': m.error, 'created_at': m.created_at}
                for m in session.scalars(select(Outbox).order_by(Outbox.id.desc()).limit(100))]

@app.put('/api/incidents/{incident_id}/postmortem', dependencies=[Depends(authorize)])
def edit_postmortem(incident_id: str, body: PostmortemInput):
    with Session.begin() as session:
        incident = session.get(Incident, incident_id)
        if not incident:
            raise HTTPException(404)
        incident.postmortem = body.text
        event(session, incident_id, 'postmortem_edited')
    return {'saved': True}

@app.post('/api/incidents/{incident_id}/tasks', status_code=202, dependencies=[Depends(authorize)])
def task(incident_id: str, body: TaskInput):
    with Session.begin() as session:
        incident = session.get(Incident, incident_id, with_for_update=True)
        if not incident:
            raise HTTPException(404)
        existing = session.scalar(select(PreventiveTask).where(PreventiveTask.incident_id == incident_id, PreventiveTask.client_id == body.client_id))
        if existing:
            return {'id': existing.id, 'duplicate': True}
        task_id = uuid.uuid4().hex
        session.add(PreventiveTask(id=task_id, incident_id=incident_id, **body.model_dump()))
        enqueue(session, incident_id, 'jira', 'task:'+task_id, {'task_id': task_id})
        event(session, incident_id, 'preventive_task_reviewed', {'task_id': task_id, 'summary': body.summary})
        return {'id': task_id, 'state': 'queued'}

@app.post('/api/deploys', status_code=201, dependencies=[Depends(authorize)])
def deploy(body: DeployInput):
    with Session.begin() as session:
        session.add(Deploy(id=uuid.uuid4().hex, **body.model_dump()))
    return {'registered': True}

# Controle do laboratório é uma área HTTP separada e não faz parte do catálogo LLM.
@app.get('/api/lab', dependencies=[Depends(authorize)])
async def lab_status():
    result = await lab_call('/status')
    with Session() as session:
        marker = session.get(KV, 'detector_episode')
        result['detector'] = {'enabled': settings.detector_enabled, **(marker.value if marker else {})}
    return result

@app.post('/api/lab/scenario', dependencies=[Depends(authorize)])
async def scenario(body: LabCommand):
    if body.start_traffic and body.scenario == 'healthy':
        raise HTTPException(422, 'Use o controle de tráfego separado para o cenário saudável')
    status = await lab_call('/status') if body.start_traffic else None
    if status and status['routing']['provider'] != 'primary':
        raise HTTPException(409, 'O provedor ativo é alternate. Restaure a saúde e aprove a reversão para primary antes de iniciar outro teste.')
    result = await lab_call('/scenario', {'scenario': body.scenario})
    if body.start_traffic:
        if status['traffic']['state'] == 'running':
            result['traffic'] = {'state': 'already_running'}
        else:
            result['traffic'] = await lab_call('/traffic', {'seconds': 300, 'workers': 12 if body.scenario == 'pool-saturation' else 4})
    if body.scenario == 'config-regression':
        with Session.begin() as session:
            session.add(Deploy(id=uuid.uuid4().hex, service='provider', version='lab-config-v2', summary='Alteração de configuração do provedor'))
    return result

@app.post('/api/lab/traffic', dependencies=[Depends(authorize)])
async def traffic(body: TrafficInput):
    return await lab_call('/traffic', body.model_dump())

@app.post('/api/replay', dependencies=[Depends(authorize)])
async def replay(body: ReplayInput):
    from .investigation import investigate as run_graph
    try:
        result = await run_graph(body.request, fixed_evidence=[e.model_dump() for e in body.evidence])
        return {'report': result['report'], 'usage': result['usage'], 'evidence': result['evidence']}
    except Exception as exc:
        raise HTTPException(422, 'Replay não concluído: '+type(exc).__name__)

@app.post('/api/lab/traffic/stop', dependencies=[Depends(authorize)])
async def stop_traffic():
    return await lab_call('/traffic/stop', {})

@app.get('/api/deploys')
def deployments():
    with Session() as session:
        return [{'id': d.id, 'service': d.service, 'version': d.version, 'at': d.at, 'summary': d.summary}
                for d in session.scalars(select(Deploy).order_by(Deploy.at.desc()).limit(50))]
