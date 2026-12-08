import asyncio
from datetime import datetime, timedelta, timezone
import pytest
from app.investigation import investigate
from app.schemas import Investigation
from app.tools import Tools


def test_rules_replay_never_queries_external_services(monkeypatch):
    async def fail(*args, **kwargs):
        raise AssertionError('Replay consulted an external service')
    monkeypatch.setattr('app.tools.read_json',fail)
    end=datetime.now(timezone.utc)
    request=Investigation(start=end-timedelta(seconds=60),end=end,mode='rules')
    evidence=[{'id':'E001','kind':'metrics','source':'snapshot','observed_at':end.isoformat(),
      'content':{'services':{'orders':{'requests':20,'error_rate':0,'p95':.1}},'missing':[]}}]
    result=asyncio.run(investigate(request,fixed_evidence=evidence))
    assert result['report']['conclusion']=='healthy'
    assert result['report']['suggested_action']=='none'
    assert result['usage']['tool_calls']==0


def test_budget_is_enforced_before_external_call(monkeypatch):
    end=datetime.now(timezone.utc)
    tools=Tools(Investigation(start=end-timedelta(seconds=60),end=end))
    tools.calls=1000
    with pytest.raises(ValueError):
        tools.consume()

def test_json_context_budget_includes_escaped_payload(monkeypatch):
    from dataclasses import replace
    import app.tools as module
    monkeypatch.setattr(module,'settings',replace(module.settings,max_context=800))
    end=datetime.now(timezone.utc)
    tools=Tools(Investigation(start=end-timedelta(seconds=60),end=end))
    tools.add('logs','Loki:payments',[{'message':'"\\\\'*5000}])
    assert sum(len(e.model_dump_json()) for e in tools.evidence)<=800
    assert tools.evidence[0].content['truncated']
    assert tools.add('logs','Loki:orders','next payload') is None
    assert tools.limits==['context']

def test_trace_normalization_keeps_causal_signals_without_payloads():
    from app.tools import compact_trace
    raw={'batches':[{'resource':{'attributes':[{'key':'service.name','value':{'stringValue':'payments'}}]},
        'scopeSpans':[{'spans':[{'name':'POST','spanId':'abc','startTimeUnixNano':'1000000','endTimeUnixNano':'801000000',
        'status':{'code':2},'attributes':[{'key':'http.response.status_code','value':{'intValue':'503'}},
        {'key':'payload','value':{'stringValue':'untrusted irrelevant document'}}]}]}]}]}
    result=compact_trace(raw,'a'*32)
    assert result['spans'][0]['service']=='payments'
    assert result['spans'][0]['duration_ms']==800
    assert result['spans'][0]['attributes']['http.response.status_code']=='503'
    assert 'payload' not in result['spans'][0]['attributes']
