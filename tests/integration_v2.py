#!/usr/bin/env python3
"""Ciclo ativo sem credenciais externas. Altera apenas o laboratório e registros sintéticos."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import time
import urllib.request
import urllib.error

BASE=os.getenv('TRACEROOT_URL','http://127.0.0.1:18000')
KEY=os.getenv('TRACEROOT_API_KEY','traceroot-local-api')

def api(path, body=None, method=None, key=KEY):
    request=urllib.request.Request(BASE+'/api'+path, data=json.dumps(body).encode() if body is not None else None,
        method=method or ('POST' if body is not None else 'GET'),headers={'Content-Type':'application/json','X-TraceRoot-Key':key})
    with urllib.request.urlopen(request,timeout=15) as response:
        return json.load(response)

def wait(check, seconds=90):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        value=check()
        if value:return value
        time.sleep(2)
    raise AssertionError('Condição não observada dentro do prazo')

def window(mode='rules'):
    end=datetime.now(timezone.utc)
    return {'service':'orders','mode':mode,'start':(end-timedelta(seconds=180)).isoformat(),'end':end.isoformat()}

def main():
    config=api('/config')
    assert config['jira']=='local' and config['telegram']=='local' and not config['external_writes'], 'Teste requer adaptadores locais e envio externo desligado'
    try:
        api('/lab/scenario',{'scenario':'error-primary'},key='invalid')
        raise AssertionError('API aceitou chave inválida')
    except urllib.error.HTTPError as exc:
        assert exc.code==403
    assert api('/lab')['routing']['provider']=='primary','Restaure a rota primary com nova proposta aprovada antes do teste'
    api('/lab/scenario',{'scenario':'error-primary'})
    try:
        api('/lab/traffic',{'seconds':300,'workers':4})
        # Esperar duas coletas; rate/increase precisa de amostras reais.
        time.sleep(15)
        iid=api('/incidents',window())['id']
        def report_ready():
            detail=api('/incidents/'+iid)
            assert detail['state']!='failed',detail
            return detail if detail['state']=='awaiting_approval' else None
        detail=wait(report_ready)
        pid=detail['proposals'][0]['id'];version=detail['proposals'][0]['version']
        assert detail['report']['conclusion']=='dependency_degradation'
        try:
            api('/proposals/'+pid+'/decision',{'version':'0'*64,'decision':'approve'})
            raise AssertionError('API aceitou versão incorreta')
        except urllib.error.HTTPError as exc:
            assert exc.code==409
        def approve(_):return api('/proposals/'+pid+'/decision',{'version':version,'decision':'approve'})
        with ThreadPoolExecutor(max_workers=2) as pool:
            approvals=list(pool.map(approve,range(2)))
        assert sum(not r['duplicate'] for r in approvals)==1,approvals
        def recovered():
            d=api('/incidents/'+iid)
            if d['state']=='needs_review':raise AssertionError(d['proposals'])
            return d if d['state']=='recovered' else None
        detail=wait(recovered,150)
        proposal=detail['proposals'][0]
        assert proposal['result']['classification']=='recovered'
        assert len([e for e in detail['events'] if e['kind']=='execution_started'])==1
        assert len([e for e in detail['events'] if e['kind']=='approval'])==1
        wait(lambda:api('/incidents/'+iid)['jira_key'])
        key=api('/incidents/'+iid)['jira_key']
        assert key.startswith('LOCAL-')
        api('/incidents/'+iid+'/postmortem',{'text':detail['postmortem']+'\n\nRevisado pelo teste ativo sintético.'},'PUT')
        task={'client_id':'integration-prevention','summary':'Revisar isolamento de dependência (sintético)','description':'Teste local; vinculado ao incidente original. Não criar ticket real.'}
        first=api('/incidents/'+iid+'/tasks',task)
        assert api('/incidents/'+iid+'/tasks',task)['id']==first['id']
        wait(lambda:any(t['jira_key'] for t in api('/incidents/'+iid)['tasks']))
        snapshot=api('/incidents/'+iid+'/snapshot')
        assert snapshot['evidence'] and 'expected' not in snapshot
        # Reversão exige OUTRA proposta e OUTRA aprovação. Restaurar falha antes de reverter.
        api('/lab/scenario',{'scenario':'healthy'})
        reverse=api('/incidents/'+iid+'/proposals?target=primary',{})
        assert reverse['version']!=version
        api('/proposals/'+reverse['id']+'/decision',{'version':reverse['version'],'decision':'approve'})
        detail=wait(recovered,150)
        assert api('/lab')['routing']['provider']=='primary'
        assert detail['jira_key']==key,'Integração criou outro mapeamento de ticket'
        output={'result':'PASS','incident_id':iid,'jira_key':key,'approvals':approvals,
                'first_action_outcome':proposal['result']['classification'],'reversal_outcome':detail['proposals'][0]['result']['classification'],
                'checks':['auth','version','concurrent_duplicates','investigation','persisted_evidence','execution','recovery','local_jira','postmortem','preventive_task_idempotency','approved_reversal']}
        Path('.runtime/integration-v2.json').write_text(json.dumps(output,indent=2)+'\n')
        print(json.dumps(output),flush=True)
    finally:
        api('/lab/scenario',{'scenario':'healthy'})

if __name__=='__main__':main()
