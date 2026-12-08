import importlib.util
from pathlib import Path
import sys
import httpx
import pytest
from fastapi.testclient import TestClient

# Executor é testado em container separado com mount de seu diretório em /executor.
def load_executor():
    path=Path('/executor/app.py')
    if not path.exists():
        pytest.skip('Execute make test-executor para verificar o contrato do executor')
    spec=importlib.util.spec_from_file_location('lab_executor',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test_executor_deduplicates_and_binds_parameters(tmp_path,monkeypatch):
    module=load_executor()
    monkeypatch.setattr(module,'DB',str(tmp_path/'receipts.db'))
    monkeypatch.setattr(module,'CONTROL',tmp_path)
    calls=[]
    async def route():return {'provider':'primary','lastOperation':'initial'}
    monkeypatch.setattr(module,'routing',route)
    class FakeClient:
        def __init__(self,*args,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def put(self,url,**kwargs):
            calls.append(kwargs)
            return httpx.Response(200,json={'provider':'alternate'},request=httpx.Request('PUT',url))
    # Patch depois de criar TestClient (ele também usa httpx internamente).
    client=TestClient(module.app)
    with client:
        monkeypatch.setattr(module.httpx,'AsyncClient',FakeClient)
        headers={'X-Lab-Key':'traceroot-local-lab'}
        body={'proposal_id':'a'*32,'expected':'primary','target':'alternate'}
        assert client.post('/actions/switch-provider',json=body,headers=headers).json()['state']=='executed'
        assert client.post('/actions/switch-provider',json=body,headers=headers).json()['state']=='executed'
        assert len(calls)==1
        changed={**body,'expected':'alternate','target':'primary'}
        assert client.post('/actions/switch-provider',json=changed,headers=headers).status_code==409
        assert client.post('/actions/switch-provider',json=body,headers={'X-Lab-Key':'bad'}).status_code==403
