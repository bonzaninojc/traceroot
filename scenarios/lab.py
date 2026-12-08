#!/usr/bin/env python3
"""Controle privado de cenários. Não importar no backend investigador."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import time
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / '.runtime/control'
MODES = {'healthy': {'delayMs': 0, 'error': False},
         'slow-primary': {'delayMs': 1500, 'error': False},
         'error-primary': {'delayMs': 0, 'error': True},
         'pool-saturation': {'delayMs': 650, 'error': False},
         'config-regression': {'delayMs': 1100, 'error': False}}

def activate(mode):
    CONTROL.mkdir(parents=True, exist_ok=True)
    tmp = CONTROL / 'fault.tmp'
    tmp.write_text(json.dumps(MODES[mode]))
    tmp.replace(CONTROL / 'fault.json')
    print(f'Laboratório: {mode}', flush=True)

def request_order(_=None):
    start = time.monotonic()
    req = urllib.request.Request('http://127.0.0.1:8080/orders', data=b'', method='POST')
    try:
        with urllib.request.urlopen(req, timeout=6) as response:
            return response.status, time.monotonic() - start
    except urllib.error.HTTPError as error:
        return error.code, time.monotonic() - start
    except (OSError, TimeoutError):
        return 0, time.monotonic() - start

def traffic(seconds, workers):
    deadline = time.monotonic() + seconds
    counts = {}
    def worker():
        result = []
        while time.monotonic() < deadline:
            result.append(request_order())
            time.sleep(.1)
        return result
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        samples = [item for result in pool.map(lambda _: worker(), range(workers)) for item in result]
    for status, _ in samples:
        counts[str(status)] = counts.get(str(status), 0) + 1
    durations = sorted(s[1] for s in samples)
    print(json.dumps({'requests': len(samples), 'status': counts,
                      'p95Seconds': durations[min(int(len(durations)*.95),len(durations)-1)] if durations else None}))
    return counts

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['prepare', 'activate', 'restore', 'traffic', 'run'])
    p.add_argument('--scenario', choices=MODES, default='slow-primary')
    p.add_argument('--seconds', type=int, default=60)
    p.add_argument('--workers', type=int, default=4)
    args = p.parse_args()
    if not 1 <= args.seconds <= 600 or not 1 <= args.workers <= 20:
        p.error('seconds deve estar entre 1 e 600; workers entre 1 e 20')
    if args.command in ('prepare', 'restore'):
        activate('healthy')
    elif args.command == 'activate':
        activate(args.scenario)
    elif args.command == 'traffic':
        traffic(args.seconds, args.workers)
    else:
        activate('healthy')
        try:
            traffic(15, args.workers)
            activate(args.scenario)
            traffic(args.seconds, args.workers)
        finally:
            activate('healthy')
        traffic(15, args.workers)

if __name__ == '__main__':
    main()
