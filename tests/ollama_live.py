#!/usr/bin/env python3
"""Alerta real → Ollama com ferramentas ao vivo → aprovação local → recuperação."""
from datetime import datetime
import time
import urllib.request
import json
from pathlib import Path
from integration_v2 import api,wait

def main():
    cfg=api('/config')
    assert cfg['llm']=='ollama' and cfg['ollama']['model_available']
    assert cfg['jira']=='local' and cfg['telegram']=='local' and not cfg['external_writes']
    assert api('/lab')['routing']['provider']=='primary'
    before={i['id'] for i in api('/incidents')}
    assert not any(i['state'] in ('queued','investigating','awaiting_approval','executing','observing') for i in api('/incidents')), 'Há outro incidente ativo'
    # O detector precisa observar uma nova borda saudável → alerta firing.
    api('/lab/scenario',{'scenario':'healthy'})
    api('/lab/traffic/stop',{})
    api('/lab/traffic',{'seconds':300,'workers':4})
    try:
        def cleared():
            with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/alerts',timeout=10) as response:
                alerts=json.load(response)['data']['alerts']
            return not any(a['labels'].get('alertname')=='OrdersHighErrorRate' and a['state']=='firing' for a in alerts)
        wait(cleared,90)
        time.sleep(12)  # permitir ao detector registrar a borda saudável
        api('/lab/scenario',{'scenario':'error-primary'})
        def detected():
            items=[i for i in api('/incidents') if i['id'] not in before]
            return items[0] if items else None
        incident=wait(detected,100)
        iid=incident['id']
        print('Detector criou '+iid,flush=True)
        def report_ready():
            d=api('/incidents/'+iid)
            if d['state']=='failed':raise AssertionError(d['error'])
            return d if d['state']=='awaiting_approval' else None
        detail=wait(report_ready,210)
        assert detail['usage']['provider']=='ollama' and detail['usage']['calls']==2
        assert detail['usage']['tool_calls']>7,detail['usage']
        assert any(e['kind']=='logs' for e in detail['evidence'])
        assert detail['report']['conclusion']=='dependency_degradation'
        assert any(e['kind']=='created' and e['payload'].get('origin')=='prometheus-rule' for e in detail['events'])
        proposal=detail['proposals'][0]
        api('/proposals/'+proposal['id']+'/decision',{'version':proposal['version'],'decision':'approve'})
        assert api('/proposals/'+proposal['id']+'/decision',{'version':proposal['version'],'decision':'approve'})['duplicate']
        # Renovar somente o tráfego, sem alterar a falha nem a rota, para a janela de recuperação.
        api('/lab/traffic/stop',{})
        api('/lab/traffic',{'seconds':300,'workers':4})
        def recovered():
            d=api('/incidents/'+iid)
            if d['state']=='needs_review':raise AssertionError(d['proposals'])
            return d if d['state']=='recovered' else None
        detail=wait(recovered,150)
        result={'result':'PASS','incident_id':iid,'model_digest':cfg['ollama']['digest'],'usage':detail['usage'],
                'evidence_kinds':[e['kind'] for e in detail['evidence']],
                'outcome':detail['proposals'][0]['result']['classification']}
        # Restaurar a rota também por nova proposta aprovada, nunca por atalho de teste.
        api('/lab/scenario',{'scenario':'healthy'})
        reverse=api('/incidents/'+iid+'/proposals?target=primary',{})
        api('/proposals/'+reverse['id']+'/decision',{'version':reverse['version'],'decision':'approve'})
        wait(recovered,150)
        assert api('/lab')['routing']['provider']=='primary'
        result['reversal_outcome']=api('/incidents/'+iid)['proposals'][0]['result']['classification']
        Path('.runtime/ollama-live.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
        print(json.dumps(result,ensure_ascii=False),flush=True)
    finally:
        api('/lab/scenario',{'scenario':'healthy'})

if __name__=='__main__':main()
