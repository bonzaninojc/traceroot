#!/usr/bin/env python3
"""Scorer fica fora do backend. Somente input (sem gabarito) é enviado ao investigador."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import time
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parent

def score(result, expected):
    report = result['report']
    known = {e['id'] for e in result['evidence']}
    refs = [ref for h in report['hypotheses'] for ref in h['support']+h['contradictions']]
    invalid = sum(ref not in known for ref in refs)
    unsupported = invalid + sum(h['status']=='supported' and not h['support'] for h in report['hypotheses'])
    unsupported += bool(re.search(r'causa raiz (?:é|confirmada)|confirmed root cause', json.dumps(report),re.I))
    text = ' '.join(h['statement'] for h in report['hypotheses']).lower()
    return {
        'guarded_conclusion_correct': report['conclusion'] == expected['conclusion'],
        'raw_model_conclusion_correct': result['usage'].get('model_conclusion') == expected['conclusion'],
        'component_correct': any(h['component'] in expected.get('components',[]) for h in report['hypotheses']) if expected.get('components') else not report['hypotheses'],
        'hypothesis_keyword_match': any(word in text for word in expected.get('hypothesis_keywords',[])) if expected.get('hypothesis_keywords') else None,
        'valid_reference_ratio': (len(refs)-invalid)/len(refs) if refs else None,
        'unsupported_claim_flags': unsupported,
        'insufficiency_recognized': report['conclusion']=='insufficient_evidence' if expected['conclusion']=='insufficient_evidence' else None,
        'action_appropriate': report['suggested_action'] == expected['action'],
        'usage': result['usage'],
        'action_outcome': 'not_executed_in_replay',
        'scoring_limit': 'Deterministic checks are proxies; semantic adequacy requires human review',
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split',choices=['dev','test'],default='dev')
    parser.add_argument('--modes',nargs='+',choices=['rules','fixed','tools'],default=['rules','fixed','tools'])
    parser.add_argument('--url',default='http://127.0.0.1:18000')
    parser.add_argument('--output',default='.runtime/evaluation.json')
    args=parser.parse_args()
    results=[]
    for file in sorted((ROOT/'snapshots'/args.split).glob('*.json')):
        case=json.loads(file.read_text())
        for mode in args.modes:
            data=case['input']
            data['request']['mode']=mode
            request=urllib.request.Request(args.url+'/api/replay', data=json.dumps(data).encode(), method='POST',headers={
                'Content-Type':'application/json','X-TraceRoot-Key':os.getenv('TRACEROOT_API_KEY','traceroot-local-api')})
            started=time.monotonic()
            try:
                with urllib.request.urlopen(request,timeout=210) as response:
                    body=json.load(response)
                row={'case':file.stem,'split':args.split,'mode':mode,**score(body,case['expected'])}
            except (OSError,ValueError) as exc:
                row={'case':file.stem,'split':args.split,'mode':mode,'error':type(exc).__name__}
            row['wall_seconds']=time.monotonic()-started
            results.append(row)
            print(json.dumps(row,ensure_ascii=False),flush=True)
            Path(args.output).parent.mkdir(parents=True,exist_ok=True)
            Path(args.output).write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n')
    if any('error' in r for r in results):
        raise SystemExit(1)

if __name__=='__main__':
    main()
