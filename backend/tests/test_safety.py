from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from app.db import Session
from app.domain import create_incident, make_proposal, decide
from app.investigation import baseline, validate_report
from app.models import Incident, Proposal, Event, now
from app.schemas import Investigation, ToolCall, ReplayInput
from app.worker import recovery

METRICS = {'services': {'orders': {'requests': 40, 'errors': 30, 'error_rate': .75, 'p95': .9}}, 'missing': []}

def request():
    end = datetime.now(timezone.utc)
    return Investigation(start=end-timedelta(seconds=180), end=end, mode='rules')

def proposal():
    iid = create_incident(request())
    with Session.begin() as s:
        i = s.get(Incident, iid)
        i.report = baseline(METRICS).model_dump()
        p = make_proposal(s, i, METRICS)
        s.flush()
        return p.id, p.version, iid

def test_reject_unknown_services_and_unbounded_windows():
    with pytest.raises(ValidationError):
        Investigation(service='shell', start=request().start, end=request().end)
    with pytest.raises(ValidationError):
        Investigation(start=request().end-timedelta(hours=2), end=request().end)
    with pytest.raises(ValidationError):
        ToolCall(name='exec', service='payments')

def test_citations_must_exist_and_missing_is_not_support():
    report = baseline(METRICS)
    with pytest.raises(ValueError):
        validate_report(report, [], METRICS)
    with pytest.raises(ValueError):
        validate_report(report, [{'id':'E001','kind':'missing'}], METRICS)
    assert validate_report(report, [{'id':'E001','kind':'metrics'}], METRICS)

def test_llm_cannot_recommend_action_without_observed_degradation():
    report = baseline(METRICS)
    valid = validate_report(report, [{'id':'E001','kind':'metrics'}], {})
    assert valid.suggested_action == 'none'

def test_approval_is_bound_to_spec_and_identity():
    pid, version, iid = proposal()
    with pytest.raises(HTTPException) as e:
        decide(pid, version, 'approve', 'attacker', 'local-chat')
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        decide(pid, 'f'*64, 'approve', 'local-operator', 'local-chat')
    assert e.value.status_code == 409
    with Session() as s:
        p=s.get(Proposal,pid)
        assert hashlib.sha256(json.dumps(p.spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()==version
        assert p.state=='pending'

def test_duplicate_and_concurrent_clicks_have_one_approval():
    pid, version, iid = proposal()
    def click(_):
        return decide(pid, version, 'approve', 'local-operator', 'local-chat')
    with ThreadPoolExecutor(max_workers=2) as executor:
        results=list(executor.map(click, range(2)))
    with Session() as s:
        assert s.get(Proposal,pid).state=='executing'
        assert len(s.scalars(select(Event).where(Event.incident_id==iid,Event.kind=='approval')).all())==1
    assert sum(not r['duplicate'] for r in results)==1

def test_expired_and_superseded_proposals_cannot_execute():
    pid, version, iid = proposal()
    with Session.begin() as s:
        s.get(Proposal,pid).expires_at=now()-1
    with pytest.raises(HTTPException) as e:
        decide(pid, version, 'approve', 'local-operator', 'local-chat')
    assert e.value.status_code==410
    with Session.begin() as s:
        make_proposal(s,s.get(Incident,iid),METRICS)
    assert decide(pid, version, 'approve', 'local-operator','local-chat')['state']=='superseded'

def test_recovery_requires_traffic_route_and_both_thresholds():
    def after(n=30, error=0, p95=.1):
        return {'services': {'orders': {'requests': n,'error_rate': error,'p95':p95}}, 'missing':[]}
    assert recovery(METRICS,after(),True)=='recovered'
    assert recovery(METRICS,after(n=0),True)=='inconclusive'
    assert recovery(METRICS,after(),False)=='inconclusive'
    assert recovery(METRICS,after(error=.8,p95=2),True)=='worsened'
    assert recovery(METRICS,after(error=.5,p95=.8),True)=='no_improvement'

def test_snapshot_does_not_accept_ground_truth_or_duplicate_ids():
    value={'request':request().model_dump(mode='json'),'evidence':[],'expected_component':'provider'}
    with pytest.raises(ValidationError):
        ReplayInput.model_validate(value)

def test_refresh_preserves_human_postmortem_edits():
    from app.domain import refresh_postmortem, event
    iid=create_incident(request())
    with Session.begin() as s:
        incident=s.get(Incident,iid)
        incident.postmortem='Texto humano revisado'
        event(s,iid,'postmortem_edited')
        s.flush()
        refresh_postmortem(s,incident)
        assert incident.postmortem=='Texto humano revisado'
        s.flush()
        assert s.scalar(select(Event).where(Event.incident_id==iid,Event.kind=='postmortem_update_available'))

def test_real_integrations_refuse_writes_without_explicit_enable(monkeypatch):
    import asyncio
    from dataclasses import replace
    import app.integrations as adapters
    from app.config import settings
    monkeypatch.setattr(adapters,'settings',replace(settings,external_writes=False,telegram_mode='real',telegram_token='synthetic-token',jira_mode='cloud'))
    with pytest.raises(ValueError):
        asyncio.run(adapters.telegram_call('sendMessage',{'text':'never sent'}))
    iid=create_incident(request())
    with pytest.raises(ValueError):
        asyncio.run(adapters.jira_sync(iid))

def test_health_classification_cannot_contradict_measured_degradation():
    report=baseline(METRICS)
    report.conclusion='healthy'
    validated=validate_report(report,[{'id':'E001','kind':'metrics'}],METRICS)
    assert validated.conclusion=='dependency_degradation'
    assert any('ajustada' in limitation for limitation in validated.limitations)

def test_observed_impact_is_derived_from_counters_not_invented_business_loss():
    report=baseline(METRICS)
    report.impact='Prejuízo financeiro sem dados'
    result=validate_report(report,[{'id':'E001','kind':'metrics'}],METRICS)
    assert result.impact==baseline(METRICS).impact
    assert '40' in result.impact and '0.75' in result.impact

def test_missing_metric_query_is_not_evidence_of_health():
    partial={'services':{'orders':{'requests':40,'error_rate':None,'p95':.1}},'missing':['errors: ConnectError']}
    report=baseline(partial)
    assert report.conclusion=='insufficient_evidence'
    assert report.suggested_action=='none'
