import asyncio
from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
import httpx
import pytest
from sqlalchemy import select
from app.db import Session
from app.domain import create_incident
from app.models import Incident, Outbox
from app.presentation import description, technical_attachment, telegram_text, title
from app.schemas import Investigation
from datetime import datetime, timedelta, timezone

REPORT = {'summary': 'Análise técnica longa', 'impact': 'Pedidos/60 s: None; erros: None; p95: None s.',
          'conclusion': 'insufficient_evidence', 'suggested_action': 'none',
          'hypotheses': [{'component': 'payments', 'statement': 'Nenhum erro encontrado', 'support': ['E001'], 'contradictions': [], 'status': 'supported'}],
          'missing_data': ['Métricas de erro ausentes'], 'next_checks': ['Verificar métricas de payments']}

def request():
    end = datetime.now(timezone.utc)
    return Investigation(service='payments', start=end-timedelta(seconds=180), end=end, mode='rules')

def incident():
    return SimpleNamespace(id='a'*32, service='payments', state='investigated', request=request().model_dump(mode='json'),
                           report=REPORT, bundle=[{'id': 'E001', 'kind': 'logs', 'content': {'lines': ['log de exemplo']}}], usage={})

def test_human_description_does_not_dump_raw_payload_or_claim_health():
    i = incident()
    doc = description(i, [{'kind': 'created', 'payload': {'origin': 'manual'}}], [], 'details.txt')
    text = json.dumps(doc, ensure_ascii=False)
    assert 'heading' in text and 'manualmente' in text
    assert 'ausência de registros não comprova ausência de falha' in text
    assert 'None' not in text and 'evidências insuficientes' in text.lower()
    assert 'Não há aprovação pendente' in text and 'details.txt' in text
    assert 'log de exemplo' not in text
    assert title(i) == '[payments] Evidências insuficientes'

def test_automatic_reason_and_action_are_descriptive():
    i = incident()
    p = {'state': 'done', 'spec': {'parameters': {'expected': 'primary', 'target': 'alternate'}}, 'result': {'classification': 'recovered'}}
    text = json.dumps(description(i, [{'kind': 'created', 'payload': {'origin': 'prometheus-rule'}}], [p], 'x.txt'), ensure_ascii=False)
    assert 'Alerta automático' in text and 'Recuperação observada' in text
    assert 'causa raiz' in text and 'primary para alternate' in text

def test_attachment_preserves_collected_logs_and_is_content_addressed():
    i = incident()
    events = [{'kind': 'created', 'payload': {'origin': 'manual'}}]
    name, raw = technical_attachment(i, events, [])
    assert name.endswith('.txt') and b'log de exemplo' in raw
    assert b'"report"' in raw and b'"timeline"' in raw
    assert technical_attachment(i, events+[{'kind': 'integration_delivered'}], []) == (name, raw)
    assert technical_attachment(i, events+[{'kind': 'approval'}], [])[0] != name

def test_report_and_outcome_telegram_are_readable_without_action_buttons():
    text = telegram_text({'incident_id': 'abc', 'service': 'payments', 'report': REPORT, 'origin': 'manual'})
    assert 'Investigação concluída' in text and 'Nenhuma ação' in text and 'None' not in text
    assert '{' not in text
    text = telegram_text({'incident_id': 'abc', 'result': {'classification': 'inconclusive'}})
    assert 'Resultado inconclusivo' in text

@pytest.mark.parametrize('action', ['none', 'switch_provider'])
def test_worker_notifies_completion_without_proposal_or_sends_approval(monkeypatch, action):
    import app.worker as worker
    iid = create_incident(request())
    report = {**REPORT, 'suggested_action': action}
    monkeypatch.setattr(worker, 'investigate', AsyncMock(return_value={'report': report, 'evidence': [], 'usage': {}, 'metrics': {}}))
    asyncio.run(worker.run_job())
    with Session() as s:
        messages = list(s.scalars(select(Outbox).where(Outbox.incident_id == iid, Outbox.channel == 'telegram')))
        assert len(messages) == 1
        assert ('spec' in messages[0].payload) == (action == 'switch_provider')
        assert messages[0].dedupe.startswith('proposal:' if action == 'switch_provider' else 'report-notice:')


def mock_jira(monkeypatch, fail_upload=False):
    import app.integrations as adapters
    requests, attachments = [], []
    def handler(req):
        requests.append(req)
        if req.url.path.endswith('/attachments'):
            if fail_upload:
                return httpx.Response(403, json={'error': 'not allowed'})
            # A successful upload exposes the same filename on subsequent reads.
            body = req.content.decode('utf-8')
            filename = body.split('filename="', 1)[1].split('"', 1)[0]
            attachments.append({'id': '1', 'filename': filename})
            return httpx.Response(200, json=attachments)
        if req.method == 'GET':
            return httpx.Response(200, json={'fields': {'attachment': attachments}})
        if req.url.path.endswith('/search/jql'):
            return httpx.Response(200, json={'issues': []})
        if req.method == 'POST':
            return httpx.Response(201, json={'key': 'KAN-99'})
        return httpx.Response(204)
    real_client = httpx.AsyncClient
    monkeypatch.setattr(adapters.httpx, 'AsyncClient', lambda **kwargs: real_client(**kwargs, transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(adapters, 'settings', replace(adapters.settings, jira_mode='cloud', external_writes=True,
        jira_url='https://example.atlassian.net', jira_email='test@example.com', jira_token='synthetic', jira_project='KAN', jira_transitions='{}'))
    return adapters, requests


def test_jira_uploads_txt_and_reuses_ticket_and_attachment(monkeypatch):
    iid = create_incident(request())
    with Session.begin() as s:
        i = s.get(Incident, iid)
        i.report, i.bundle = REPORT, incident().bundle
    adapters, requests = mock_jira(monkeypatch)
    asyncio.run(adapters.jira_sync(iid))
    asyncio.run(adapters.jira_sync(iid))
    uploads = [r for r in requests if r.url.path.endswith('/attachments')]
    creates = [r for r in requests if r.url.path.endswith('/issue') and r.method == 'POST']
    assert len(uploads) == 1 and len(creates) == 1
    assert uploads[0].headers['X-Atlassian-Token'] == 'no-check'
    assert b'log de exemplo' in uploads[0].content
    assert json.loads(creates[0].content)['fields']['summary'] == '[payments] Evidências insuficientes'
    assert any(r.method == 'PUT' for r in requests)


def test_upload_failure_preserves_mapping_and_is_not_silently_successful(monkeypatch):
    iid = create_incident(request())
    adapters, requests = mock_jira(monkeypatch, fail_upload=True)
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(adapters.jira_sync(iid))
    with Session() as s:
        assert s.get(Incident, iid).jira_key == 'KAN-99'


def test_telegram_report_uses_configured_chat_without_keyboard(monkeypatch):
    import app.integrations as adapters
    call = AsyncMock(return_value={'message_id': 1})
    monkeypatch.setattr(adapters, 'settings', replace(adapters.settings, telegram_mode='real', telegram_chat='123'))
    monkeypatch.setattr(adapters, 'telegram_call', call)
    asyncio.run(adapters.telegram_send({'incident_id': 'abc', 'service': 'payments', 'report': REPORT}))
    method, body = call.call_args.args
    assert method == 'sendMessage' and body['chat_id'] == '123'
    assert 'reply_markup' not in body and len(body['text']) <= 4000


def test_opening_notification_and_jira_do_not_claim_completed_report():
    i = incident()
    i.report = {}
    i.state = 'queued'
    text = json.dumps(description(i, [{'kind': 'created', 'payload': {'origin': 'prometheus-rule'}}], [], 'x.txt'), ensure_ascii=False)
    assert 'em andamento' in text and 'ainda está sendo preparado' in text
    assert 'Investigação automática iniciada' in title(i)
    notice = telegram_text({'incident_id': i.id, 'service': i.service, 'event': 'detected'})
    assert 'detectado automaticamente' in notice and 'Nenhuma ação foi executada' in notice
