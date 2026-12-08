#!/usr/bin/env python3
"""Inferência REAL Ollama: snapshot fixo e planejamento por ferramentas de replay."""
import argparse
import json
from pathlib import Path
import time
from integration_v2 import api,BASE,KEY
import urllib.request

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--modes',nargs='+',choices=['fixed','tools'],default=['fixed','tools'])
    args=parser.parse_args()
    cfg=api('/config')
    assert cfg['llm']=='ollama' and cfg['ollama']['model_available'],cfg
    fixture=json.loads(Path('evaluation/snapshots/dev/provider-timeout.json').read_text())['input']
    rows=[]
    for mode in args.modes:
        fixture['request']['mode']=mode
        request=urllib.request.Request(BASE+'/api/replay',data=json.dumps(fixture).encode(),method='POST',headers={'Content-Type':'application/json','X-TraceRoot-Key':KEY})
        started=time.monotonic()
        with urllib.request.urlopen(request,timeout=210) as response:
            result=json.load(response)
        assert result['usage']['provider']=='ollama'
        assert result['usage']['input_tokens']>0 and result['usage']['output_tokens']>0
        known={e['id'] for e in result['evidence']}
        assert all(ref in known for h in result['report']['hypotheses'] for ref in h['support']+h['contradictions'])
        assert result['usage']['calls']==(1 if mode=='fixed' else 2)
        if mode=='tools':assert result['usage']['tool_calls']>0
        assert result['report']['conclusion']=='dependency_degradation'
        rows.append({'mode':mode,'wall_seconds':time.monotonic()-started,'report':result['report'],'usage':result['usage']})
        print(json.dumps({'mode':mode,'result':'PASS','usage':result['usage']},ensure_ascii=False),flush=True)
    Path('.runtime/ollama-smoke.json').write_text(json.dumps({'result':'PASS','model_digest':cfg['ollama']['digest'],'results':rows},ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
