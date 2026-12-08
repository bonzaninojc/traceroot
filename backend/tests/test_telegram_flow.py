import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
import httpx
import pytest
from sqlalchemy import select
from app.db import Session
from app.domain import create_incident, make_proposal, decide
from app.models import Incident, Proposal, Outbox, KV, Event, now
from app.schemas import Investigation
from app.presentation import telegram_text, execution_reason
import app.integrations as adapters
import app.worker as worker

DEGRADED = {'services': {'orders': {'requests': 50, 'error_rate': 1., 'p95': .9}}, 'missing': []}


def proposal():
    end = datetime.now(timezone.utc)
    iid = create_incident(Investigation(start=end-timedelta(seconds=180), end=end, mode='rules'))
    with Session.begin() as s:
        i = s.get(Incident, iid)
        i.report = {'impact': '50 pedidos/min', 'hypotheses': []}
        p = make_proposal(s, i, DEGRADED)
        s.flush()
        return iid, p.id, p.version


def updates(monkeypatch, pid, command='d', user='local-operator', ack_error=False):
    packet = {'update_id': 123, 'callback_query': {'id': 'callback', 'data': command+':'+pid,
        'from': {'id': user}, 'message': {'chat': {'id': 'local-chat'}}}}
    async def call(method, data):
        if method == 'getUpdates':
            return [packet]
        if ack_error:
            raise httpx.HTTPStatusError('expired', request=httpx.Request('POST', 'https://example.com'), response=httpx.Response(400))
        return True
    mock = AsyncMock(side_effect=call)
    monkeypatch.setattr(adapters, 'telegram_call', mock)
    return mock


def test_details_is_durable_full_message_without_approving(monkeypatch):
    iid, pid, _ = proposal()
    updates(monkeypatch, pid)
    asyncio.run(adapters.poll_telegram())
    asyncio.run(adapters.poll_telegram())
    with Session() as s:
        assert s.get(Proposal, pid).state == 'pending'
        messages = list(s.scalars(select(Outbox).where(Outbox.dedupe == 'details:123')))
        assert len(messages) == 1
        text = telegram_text(messages[0].payload)
        assert 'Pré-condições' in text and 'Versão:' in text and 'não aprova' in text
        assert len(text) > 200
        assert s.get(KV, 'telegram_offset').value['offset'] == 124


def test_details_message_does_not_attach_approval_keyboard(monkeypatch):
    iid, pid, _ = proposal()
    updates(monkeypatch, pid)
    asyncio.run(adapters.poll_telegram())
    with Session() as s:
        payload = s.scalar(select(Outbox).where(Outbox.dedupe == 'details:123')).payload
    call = AsyncMock(return_value={'message_id': 7})
    monkeypatch.setattr(adapters, 'telegram_call', call)
    monkeypatch.setattr(adapters, 'settings', replace(adapters.settings, telegram_mode='real'))
    asyncio.run(adapters.telegram_send(payload))
    assert 'reply_markup' not in call.call_args.args[1]


@pytest.mark.parametrize('command, expected', [('a', 'executing'), ('r', 'rejected')])
def test_decision_notifies_once_and_duplicate_click_does_not_execute_again(monkeypatch, command, expected):
    iid, pid, _ = proposal()
    updates(monkeypatch, pid, command)
    asyncio.run(adapters.poll_telegram())
    asyncio.run(adapters.poll_telegram())
    with Session() as s:
        assert s.get(Proposal, pid).state == expected
        messages = list(s.scalars(select(Outbox).where(Outbox.dedupe == 'decision-notice:'+pid)))
        assert len(messages) == 1
        assert messages[0].payload['decision'] == ('approve' if command == 'a' else 'reject')
        assert 'causa do incidente' in telegram_text(messages[0].payload) if command == 'a' else 'rejeitada' in telegram_text(messages[0].payload)


def test_callback_ack_expiry_does_not_stall_offset_or_lose_details(monkeypatch):
    iid, pid, _ = proposal()
    updates(monkeypatch, pid, ack_error=True)
    asyncio.run(adapters.poll_telegram())
    with Session() as s:
        assert s.get(KV, 'telegram_offset').value['offset'] == 124
        assert s.scalar(select(Outbox).where(Outbox.dedupe == 'details:123'))


def test_unauthorized_details_does_not_send_incident_data(monkeypatch):
    iid, pid, _ = proposal()
    updates(monkeypatch, pid, user='intruder')
    asyncio.run(adapters.poll_telegram())
    with Session() as s:
        assert not s.scalar(select(Outbox).where(Outbox.dedupe == 'details:123'))
        assert s.get(Proposal, pid).state == 'pending'


def test_approved_but_no_traffic_reports_block_and_never_calls_executor(monkeypatch):
    iid, pid, version = proposal()
    decide(pid, version, 'approve', 'local-operator', 'local-chat')
    metrics = {'services': {'orders': {'requests': 0, 'error_rate': None, 'p95': None}}, 'missing': []}
    monkeypatch.setattr(worker.Tools, 'metric_snapshot', AsyncMock(return_value=metrics))
    executor = AsyncMock()
    monkeypatch.setattr(worker, 'lab_call', executor)
    asyncio.run(worker.execute_one())
    asyncio.run(worker.execute_one())
    executor.assert_not_awaited()
    with Session() as s:
        p = s.get(Proposal, pid)
        assert p.state == 'not_applicable'
        assert p.result['execution']['reason_code'] == 'insufficient_requests'
        notice = s.scalar(select(Outbox).where(Outbox.dedupe == 'execution-notice:'+pid))
        assert 'nova proposta' in telegram_text(notice.payload)
        assert s.get(Incident, iid).state == 'needs_review'
        assert len(list(s.scalars(select(Event).where(Event.incident_id == iid, Event.kind == 'execution_started')))) == 1


def test_executed_action_notifies_observation_and_final_recovery(monkeypatch):
    iid, pid, version = proposal()
    decide(pid, version, 'approve', 'local-operator', 'local-chat')
    monkeypatch.setattr(worker.Tools, 'metric_snapshot', AsyncMock(return_value=DEGRADED))
    monkeypatch.setattr(worker, 'lab_call', AsyncMock(return_value={'state': 'executed', 'routing': {'provider': 'alternate'}}))
    asyncio.run(worker.execute_one())
    with Session.begin() as s:
        p = s.get(Proposal, pid)
        assert p.state == 'observing'
        p.observe_until = now()-1
        notice = s.scalar(select(Outbox).where(Outbox.dedupe == 'execution-notice:'+pid))
        assert 'observação de 75 segundos' in telegram_text(notice.payload)
    healthy = {'services': {'orders': {'requests': 50, 'error_rate': 0., 'p95': .1}}, 'missing': []}
    monkeypatch.setattr(worker.Tools, 'metric_snapshot', AsyncMock(return_value=healthy))
    monkeypatch.setattr(worker, 'lab_call', AsyncMock(return_value={'provider': 'alternate', 'lastOperation': pid}))
    asyncio.run(worker.observe_one())
    with Session() as s:
        assert s.get(Incident, iid).state == 'recovered'
        assert s.scalar(select(Outbox).where(Outbox.dedupe == 'telegram-outcome:'+pid, Outbox.channel == 'telegram'))


@pytest.mark.parametrize('metrics, expired, expected', [
    (DEGRADED, True, 'expired'),
    ({'services': {}, 'missing': ['query failed']}, False, 'metrics_unavailable'),
    ({'services': {'orders': {'requests': 50, 'error_rate': None}}, 'missing': []}, False, 'metrics_unavailable'),
    ({'services': {'orders': {'requests': 50, 'error_rate': 0}}, 'missing': []}, False, 'degradation_not_present'),
])
def test_execution_block_reasons_remain_distinct(metrics, expired, expected):
    spec = {'expires_at': now()-1 if expired else now()+600, 'parameters': {'target': 'alternate'}}
    assert worker.execution_block(spec, metrics, now())['reason_code'] == expected


def test_legacy_blocked_result_explains_missing_traffic():
    execution = {'reason': 'Proposta expirada ou degradação não sustentada pelas métricas atuais',
                 'metrics': {'services': {'orders': {'requests': 0}}}}
    assert 'Tráfego insuficiente' in execution_reason(execution)
