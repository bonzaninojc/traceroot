import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from sqlalchemy import select
import pytest
from app.db import Session
from app.domain import create_incident
from app.models import Incident, KV, Event, Outbox
from app.schemas import Investigation, LabCommand
import app.worker as worker


def request():
    end = datetime.now(timezone.utc)
    return Investigation(start=end-timedelta(seconds=180), end=end, mode='rules')


def alerts(firing=True):
    return {'data': {'alerts': [{'labels': {'alertname': 'OrdersHighErrorRate'}, 'state': 'firing'}] if firing else []}}


def setup_detector(monkeypatch):
    reader = AsyncMock(return_value=alerts())
    monkeypatch.setattr(worker, 'settings', replace(worker.settings, detector_enabled=True))
    monkeypatch.setattr(worker, 'read_json', reader)
    return reader


def test_old_manual_review_does_not_block_new_automatic_episode(monkeypatch):
    setup_detector(monkeypatch)
    old = create_incident(request())
    with Session.begin() as s:
        s.get(Incident, old).state = 'needs_review'
    asyncio.run(worker.detector())
    asyncio.run(worker.detector())
    with Session() as s:
        origins = list(s.scalars(select(Event).where(Event.kind == 'created')))
        automatic = [e for e in origins if e.payload['origin'] == 'prometheus-rule']
        assert len(automatic) == 1
        iid = automatic[0].incident_id
        assert s.get(Incident, iid).state == 'queued'
        assert s.get(KV, 'detector_episode').value['incident_id'] == iid
        notifications = list(s.scalars(select(Outbox).where(Outbox.incident_id == iid)))
        assert {m.channel for m in notifications} == {'jira', 'telegram'}
        assert next(m for m in notifications if m.channel == 'telegram').payload['event'] == 'detected'


def test_busy_operation_defers_episode_instead_of_consuming_it(monkeypatch):
    setup_detector(monkeypatch)
    busy = create_incident(request())
    with Session.begin() as s:
        s.get(Incident, busy).state = 'observing'
    asyncio.run(worker.detector())
    with Session() as s:
        marker = s.get(KV, 'detector_episode').value
        assert marker['active'] and not marker['handled'] and marker['blocked_by'] == busy
        assert len(list(s.scalars(select(Incident)))) == 1
    with Session.begin() as s:
        s.get(Incident, busy).state = 'recovered'
    asyncio.run(worker.detector())
    with Session() as s:
        assert len(list(s.scalars(select(Incident)))) == 2
        assert s.get(KV, 'detector_episode').value['handled']


def test_clear_alert_allows_new_episode_without_duplicate_for_same_episode(monkeypatch):
    reader = setup_detector(monkeypatch)
    asyncio.run(worker.detector())
    with Session.begin() as s:
        first = s.get(KV, 'detector_episode').value['incident_id']
        s.get(Incident, first).state = 'needs_review'
    asyncio.run(worker.detector())
    reader.return_value = alerts(False)
    asyncio.run(worker.detector())
    reader.return_value = alerts()
    asyncio.run(worker.detector())
    with Session() as s:
        assert len(list(s.scalars(select(Incident)))) == 2
        assert s.get(KV, 'detector_episode').value['incident_id'] != first


def test_disabled_detector_does_not_query_or_create(monkeypatch):
    reader = setup_detector(monkeypatch)
    monkeypatch.setattr(worker, 'settings', replace(worker.settings, detector_enabled=False))
    asyncio.run(worker.detector())
    reader.assert_not_awaited()
    with Session() as s:
        assert not list(s.scalars(select(Incident)))


def test_legacy_active_marker_does_not_reopen_same_episode(monkeypatch):
    setup_detector(monkeypatch)
    with Session.begin() as s:
        s.add(KV(key='detector_episode', value={'active': True}))
    asyncio.run(worker.detector())
    with Session() as s:
        assert not list(s.scalars(select(Incident)))
        assert s.get(KV, 'detector_episode').value['handled']


def test_lab_activation_starts_traffic_and_does_not_change_route(monkeypatch):
    import app.main as api
    call = AsyncMock(side_effect=[{'routing': {'provider': 'primary'}, 'traffic': {'state': 'idle'}},
                                 {'activated': 'slow-primary'}, {'state': 'started'}])
    monkeypatch.setattr(api, 'lab_call', call)
    result = asyncio.run(api.scenario(LabCommand(scenario='slow-primary', start_traffic=True)))
    assert result['traffic']['state'] == 'started'
    assert [c.args for c in call.call_args_list] == [('/status',), ('/scenario', {'scenario': 'slow-primary'}), ('/traffic', {'seconds': 300, 'workers': 4})]


def test_lab_activation_reuses_running_traffic(monkeypatch):
    import app.main as api
    call = AsyncMock(side_effect=[{'routing': {'provider': 'primary'}, 'traffic': {'state': 'running'}}, {'activated': 'pool-saturation'}])
    monkeypatch.setattr(api, 'lab_call', call)
    result = asyncio.run(api.scenario(LabCommand(scenario='pool-saturation', start_traffic=True)))
    assert result['traffic']['state'] == 'already_running' and call.await_count == 2


def test_lab_blocks_alternate_before_activating_fault_or_traffic(monkeypatch):
    import app.main as api
    from fastapi import HTTPException
    call = AsyncMock(return_value={'routing': {'provider': 'alternate'}, 'traffic': {'state': 'idle'}})
    monkeypatch.setattr(api, 'lab_call', call)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(api.scenario(LabCommand(scenario='slow-primary', start_traffic=True)))
    assert exc.value.status_code == 409 and call.await_count == 1


def test_api_compatible_activation_does_not_implicitly_start_load(monkeypatch):
    import app.main as api
    call = AsyncMock(return_value={'activated': 'error-primary'})
    monkeypatch.setattr(api, 'lab_call', call)
    asyncio.run(api.scenario(LabCommand(scenario='error-primary')))
    call.assert_awaited_once_with('/scenario', {'scenario': 'error-primary'})
