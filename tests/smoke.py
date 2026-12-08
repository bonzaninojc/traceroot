#!/usr/bin/env python3
"""Teste real do laboratório; requer Compose ativo. Nunca usa integrações externas."""
import importlib.util
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request

spec = importlib.util.spec_from_file_location('lab', Path(__file__).resolve().parents[1] / 'scenarios/lab.py')
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)

def get(url, params=None):
    if params:
        url += '?' + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.load(r)

def eventually(check, seconds=90):
    deadline = time.monotonic() + seconds
    last = None
    while time.monotonic() < deadline:
        try:
            value = check()
            if value:
                return value
        except (OSError, ValueError, KeyError) as exc:
            last = exc
        time.sleep(2)
    raise AssertionError(f'Condição não observada em {seconds}s: {last}')

def metrics_ready():
    data = get('http://127.0.0.1:9090/api/v1/query', {'query': 'http_server_requests_seconds_count{uri="/orders",status="201"}'})
    return data['data']['result']

def correlated_trace():
    streams = get('http://127.0.0.1:3100/loki/api/v1/query_range', {
        'query': '{service="orders"} |= "order_created"', 'limit': 50})['data']['result']
    for stream in streams:
        for _, line in stream['values']:
            trace_id = json.loads(line).get('trace_id')
            if trace_id:
                trace = get('http://127.0.0.1:3200/api/traces/' + trace_id)
                text = json.dumps(trace)
                if all('"stringValue": "' + name + '"' in text for name in ('orders', 'payments', 'provider')):
                    return trace_id
    return None

def main():
    for port in (8080, 8082, 8083):
        eventually(lambda: get(f'http://127.0.0.1:{port}/actuator/health')['status'] == 'UP', 180)
    lab.activate('healthy')
    try:
        eventually(lambda: lab.request_order()[0] == 201, 30)
        lab.activate('slow-primary')
        def timeout_observed():
            status, duration = lab.request_order()
            return status == 502 and .7 < duration < 2.5
        eventually(timeout_observed, 15)
        lab.activate('error-primary')
        eventually(lambda: lab.request_order()[0] == 502, 15)
        with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8083/alternate/charge', data=b'', method='POST'), timeout=5) as response:
            assert response.status == 200
        # Tráfego sustentado para exercitar rate(), regra e histogramas reais.
        lab.traffic(40, 2)
        eventually(lambda: any(a['labels']['alertname'] == 'OrdersHighErrorRate' and a['state'] == 'firing'
                              for a in get('http://127.0.0.1:9090/api/v1/alerts')['data']['alerts']))
    finally:
        lab.activate('healthy')
    eventually(lambda: lab.request_order()[0] == 201, 15)
    eventually(metrics_ready)
    trace_id = eventually(correlated_trace)
    p95 = get('http://127.0.0.1:9090/api/v1/query', {'query': 'histogram_quantile(0.95, sum by(le) (rate(http_server_requests_seconds_bucket{service="orders",uri="/orders"}[5m])))'})
    assert p95['data']['result'], 'Histograma ausente'
    dashboard = urllib.request.Request('http://127.0.0.1:' + os.environ.get('GRAFANA_PORT', '3300') + '/api/dashboards/uid/traceroot-lab')
    import base64
    token = base64.b64encode(('admin:' + os.environ.get('GRAFANA_ADMIN_PASSWORD', 'traceroot-local')).encode()).decode()
    dashboard.add_header('Authorization', 'Basic ' + token)
    with urllib.request.urlopen(dashboard, timeout=10) as r:
        assert json.load(r)['dashboard']['uid'] == 'traceroot-lab'
    result = {'result': 'PASS', 'checks': ['healthy', 'timeout', '5xx', 'alternate', 'restore', 'metrics', 'alert', 'histogram', 'logs', 'distributed_trace', 'dashboard'], 'traceId': trace_id}
    output = Path(__file__).resolve().parents[1] / '.runtime/smoke-result.json'
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))

if __name__ == '__main__':
    main()
