"""Controle do laboratório e executor tipado. Não é importado pelo investigador."""
import asyncio
from contextlib import asynccontextmanager
import hmac
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Literal
import uuid
import httpx
from fastapi import FastAPI, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

KEY = os.getenv('LAB_API_KEY', 'traceroot-local-lab')
PAYMENTS = os.getenv('PAYMENTS_URL', 'http://payments:8080')
CONTROL = Path(os.getenv('CONTROL_DIR', '/lab/control'))
DB = os.getenv('EXECUTOR_DB', '/data/receipts.db')
MODES = {'healthy': {'delayMs': 0, 'error': False},
         'slow-primary': {'delayMs': 1500, 'error': False},
         'error-primary': {'delayMs': 0, 'error': True},
         'pool-saturation': {'delayMs': 650, 'error': False},
         'config-regression': {'delayMs': 1100, 'error': False}}

def connect():
    db = sqlite3.connect(DB, timeout=10)
    db.execute('PRAGMA journal_mode=WAL')
    return db

@asynccontextmanager
async def lifespan(app):
    CONTROL.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, spec TEXT NOT NULL, state TEXT NOT NULL, result TEXT NOT NULL)')
        db.execute("UPDATE receipts SET state='unknown' WHERE state='executing'")
    yield

app = FastAPI(title='TraceRoot Lab Control (private)', lifespan=lifespan)

def authorize(x_lab_key: str = Header(default='')):
    if not hmac.compare_digest(KEY, x_lab_key):
        raise HTTPException(403, 'Unauthorized lab caller')

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Action(Strict):
    proposal_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    expected: Literal['primary', 'alternate']
    target: Literal['primary', 'alternate']

class Scenario(Strict):
    scenario: Literal['healthy', 'slow-primary', 'error-primary', 'pool-saturation', 'config-regression']

class Traffic(Strict):
    seconds: int = Field(default=90, ge=5, le=300)
    workers: int = Field(default=4, ge=1, le=12)

async def routing():
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        response = await client.get(PAYMENTS + '/internal/routing', headers={'X-Lab-Key': KEY})
        response.raise_for_status()
        return response.json()

@app.get('/status', dependencies=[Depends(authorize)])
async def status():
    # Somente UI do laboratório; nunca disponibilizar como ferramenta LLM.
    fault = json.loads((CONTROL / 'fault.json').read_text())
    return {'routing': await routing(), 'control': fault, 'traffic': traffic_status}

action_lock = asyncio.Lock()

@app.post('/actions/switch-provider', dependencies=[Depends(authorize)])
async def switch(action: Action):
    async with action_lock:
        return await perform_switch(action)

async def perform_switch(action: Action):
    if action.expected == action.target:
        raise HTTPException(422, 'Expected and target must differ')
    spec = action.model_dump_json()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        existing = db.execute('SELECT spec,state,result FROM receipts WHERE id=?', (action.proposal_id,)).fetchone()
        if existing:
            if existing[0] != spec:
                raise HTTPException(409, 'Operation ID already bound to different parameters')
            return {'state': existing[1], 'routing': json.loads(existing[2])}
        current = await routing()
        if current['provider'] != action.expected:
            raise HTTPException(409, 'Precondition failed: provider changed')
        db.execute('INSERT INTO receipts VALUES (?,?,?,?)', (action.proposal_id, spec, 'executing', '{}'))
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await client.put(PAYMENTS + '/internal/routing', headers={'X-Lab-Key': KEY},
                json={'expected': action.expected, 'target': action.target, 'operationId': action.proposal_id})
            response.raise_for_status()
            result = response.json()
        state = 'executed'
    except (httpx.HTTPError, ValueError):
        # Nunca repetir cegamente uma escrita cujo resultado ficou desconhecido.
        result, state = {}, 'unknown'
    with connect() as db:
        db.execute('UPDATE receipts SET state=?,result=? WHERE id=?', (state, json.dumps(result), action.proposal_id))
    return {'state': state, 'routing': result}

@app.get('/routing', dependencies=[Depends(authorize)])
async def get_routing():
    return await routing()

@app.post('/scenario', dependencies=[Depends(authorize)])
async def scenario(command: Scenario):
    tmp = CONTROL / (uuid.uuid4().hex + '.tmp')
    tmp.write_text(json.dumps(MODES[command.scenario]))
    tmp.replace(CONTROL / 'fault.json')
    return {'activated': command.scenario, 'at': time.time()}

traffic_task = None
traffic_status = {'state': 'idle', 'requests': 0, 'errors': 0}

async def generate_traffic(config):
    global traffic_status
    traffic_status = {'state': 'running', 'requests': 0, 'errors': 0, 'until': time.time()+config.seconds}
    deadline = time.monotonic()+config.seconds
    async with httpx.AsyncClient(timeout=6, trust_env=False) as client:
        async def worker():
            while time.monotonic() < deadline:
                try:
                    response = await client.post('http://orders:8080/orders')
                    failed = response.status_code != 201
                except httpx.HTTPError:
                    failed = True
                traffic_status['requests'] += 1
                traffic_status['errors'] += int(failed)
                await asyncio.sleep(.1)
        await asyncio.gather(*(worker() for _ in range(config.workers)))
    traffic_status['state'] = 'complete'

@app.post('/traffic', dependencies=[Depends(authorize)])
async def traffic(config: Traffic):
    global traffic_task
    if traffic_task and not traffic_task.done():
        raise HTTPException(409, 'Traffic already running')
    traffic_task = asyncio.create_task(generate_traffic(config))
    return {'state': 'started'}

@app.get('/health')
async def health():
    return {'status': 'ok'}

@app.post('/traffic/stop', dependencies=[Depends(authorize)])
async def stop_traffic():
    global traffic_task
    if traffic_task and not traffic_task.done():
        traffic_task.cancel()
        await asyncio.gather(traffic_task, return_exceptions=True)
        traffic_status['state'] = 'stopped'
    return traffic_status
