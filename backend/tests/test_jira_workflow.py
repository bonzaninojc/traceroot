import asyncio
from dataclasses import replace
import json
from types import SimpleNamespace
import httpx
import pytest
from app.integrations import jira_move, jira_workflow_state
import app.integrations as adapters

MAPPING = {'queued': '10000', 'investigating': '3', 'awaiting_approval': '10001',
           'executing': '3', 'observing': '3', 'needs_review': '10001', 'failed': '10001',
           'recovered': '10002', 'completed': '10002'}
NAMES = {'10000': 'To Do', '3': 'In Progress', '10001': 'In Review', '10002': 'Done'}
TRANSITIONS = [{'id': tid, 'to': {'id': sid}, 'isAvailable': True}
               for tid, sid in [('11', '10000'), ('21', '3'), ('31', '10001'), ('41', '10002')]]


def run(monkeypatch, state, current='10000', report=None, choices=None, confirm=True, legacy=None):
    monkeypatch.setattr(adapters, 'settings', replace(adapters.settings, jira_url='https://example.atlassian.net',
        jira_status_map=json.dumps(MAPPING), jira_transitions=json.dumps(legacy or {})))
    posts = []
    status = current
    def handler(req):
        nonlocal status
        if req.url.path.endswith('/transitions'):
            if req.method == 'GET':
                return httpx.Response(200, json={'transitions': TRANSITIONS if choices is None else choices})
            data = json.loads(req.content)
            posts.append(data['transition']['id'])
            if confirm:
                status = next(t['to']['id'] for t in TRANSITIONS if t['id'] == posts[-1])
            return httpx.Response(204)
        return httpx.Response(200, json={'fields': {'status': {'id': status, 'name': NAMES[status]}}})
    async def execute():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await jira_move(client, 'KAN-5', SimpleNamespace(state=state, report=report or {}))
            # Uma segunda sincronização no mesmo destino não deve repetir POST.
            again = await jira_move(client, 'KAN-5', SimpleNamespace(state=state, report=report or {}))
            return result, again
    return asyncio.run(execute()), posts


@pytest.mark.parametrize('state,target,transition', [
    ('queued', '10000', None), ('investigating', '3', '21'), ('awaiting_approval', '10001', '31'),
    ('executing', '3', '21'), ('observing', '3', '21'), ('needs_review', '10001', '31'),
    ('failed', '10001', '31'), ('recovered', '10002', '41')])
def test_pipeline_moves_to_correct_status_once(monkeypatch, state, target, transition):
    (result, again), posts = run(monkeypatch, state)
    assert result['id'] == target and again['changed'] is False
    assert posts == ([transition] if transition else [])


def test_blocked_incident_is_not_done_and_can_leave_done_on_new_cycle(monkeypatch):
    (result, _), posts = run(monkeypatch, 'needs_review', current='10002')
    assert result['name'] == 'In Review' and posts == ['31']


@pytest.mark.parametrize('conclusion,target', [('healthy', '10002'), ('insufficient_evidence', '10001'), ('dependency_degradation', '10001')])
def test_completed_investigation_needs_health_evidence_for_done(monkeypatch, conclusion, target):
    (result, _), _ = run(monkeypatch, 'investigated', report={'conclusion': conclusion})
    assert result['id'] == target


def test_missing_transition_is_visible_failure(monkeypatch):
    with pytest.raises(ValueError, match='indisponível'):
        run(monkeypatch, 'awaiting_approval', choices=[])


def test_conflicting_legacy_destination_does_not_move(monkeypatch):
    with pytest.raises(ValueError, match='destinos diferentes'):
        run(monkeypatch, 'awaiting_approval', legacy={'awaiting_approval': '41'})


def test_unconfirmed_transition_is_not_reported_as_success(monkeypatch):
    with pytest.raises(ValueError, match='não confirmou'):
        run(monkeypatch, 'investigating', confirm=False)
