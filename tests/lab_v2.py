#!/usr/bin/env python3
"""Verifica pressão real de conexões HTTP e alteração de configuração registrada."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
from integration_v2 import api,wait,window

def query(expr):
    with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/query?'+urllib.parse.urlencode({'query':expr}),timeout=10) as response:
        return json.load(response)['data']['result']

def main():
    config=api('/config')
    assert config['jira']=='local' and config['telegram']=='local' and not config['external_writes']
    assert api('/lab')['routing']['provider']=='primary'
    api('/lab/traffic/stop',{})
    api('/lab/scenario',{'scenario':'pool-saturation'})
    api('/lab/traffic',{'seconds':180,'workers':12})
    try:
        wait(lambda:any(float(i['value'][1])>0 for i in query('provider_pool_pending{service="payments"}')),30)
        time.sleep(15)
        iid=api('/incidents',window())['id']
        def ready():
            d=api('/incidents/'+iid)
            assert d['state']!='failed',d
            return d if d['state']=='awaiting_approval' else None
        detail=wait(ready)
        metric=next(e for e in detail['evidence'] if e['kind']=='metrics')
        assert metric['content']['services']['payments']['pool_pressure']>0,metric
        # Garantir que o detector viu a ocorrência; a proposta pendente impede incidente duplicado.
        time.sleep(12)
        api('/lab/traffic/stop',{})
        api('/lab/scenario',{'scenario':'healthy'})
        time.sleep(2)
        api('/lab/scenario',{'scenario':'config-regression'})
        deploy=api('/deploys')[0]
        assert deploy['service']=='provider' and deploy['version']=='lab-config-v2'
        assert 'scenario' not in deploy['summary'] and 'delay' not in deploy['summary']
        time.sleep(2)
        started=time.monotonic()
        with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8080/orders',data=b'',method='POST'),timeout=6):
            raise AssertionError('Regressão não produziu falha')
    except urllib.error.HTTPError as exc:
        assert exc.code==502
        duration=time.monotonic()-started
        assert .7<duration<2.5,duration
        result={'result':'PASS','incident_id':iid,'pool_pressure':metric['content']['services']['payments']['pool_pressure'],
                'config_deploy':deploy,'config_request_status':exc.code,'config_request_seconds':duration}

    finally:
        api('/lab/scenario',{'scenario':'healthy'})
        if 'detail' in locals() and detail['proposals']:
            p=detail['proposals'][0]
            api('/proposals/'+p['id']+'/decision',{'version':p['version'],'decision':'reject'})
        api('/lab/traffic/stop',{})
    import smoke
    smoke.eventually(lambda: smoke.lab.request_order()[0]==201,15)
    result['trace_id']=smoke.eventually(smoke.correlated_trace)
    Path('.runtime/lab-v2.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)

if __name__=='__main__':main()
