"""Somente leitura: consultas predefinidas. Nenhuma ferramenta conhece o controle do lab."""
import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import time
import httpx
from sqlalchemy import select
from .config import settings
from .db import Session
from .models import Deploy, Incident
from .schemas import Evidence, Investigation, ToolCall

DEPENDENCIES = {"orders": ["payments"], "payments": ["provider"], "provider": []}

async def read_json(url, params=None, timeout=8):
    # Respostas externas são limitadas antes de entrar na memória/contexto.
    async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
        async with client.stream("GET", url, params=params) as response:
            response.raise_for_status()
            chunks, size = [], 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > 256_000:
                    raise ValueError("Resposta excede 256 KB")
                chunks.append(chunk)
            return json.loads(b"".join(chunks))

def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None

def compact_trace(value, trace_id):
    spans = []
    for batch in value.get("batches", value.get("resourceSpans", [])):
        resource = {a["key"]: next(iter(a.get("value", {}).values()), None)
                    for a in batch.get("resource", {}).get("attributes", [])}
        for scope in batch.get("scopeSpans", batch.get("instrumentationLibrarySpans", [])):
            for span in scope.get("spans", []):
                attrs = {a["key"]: next(iter(a.get("value", {}).values()), None)
                         for a in span.get("attributes", []) if a["key"] in {
                             "http.response.status_code", "http.status_code", "server.address", "error.type", "url.path"}}
                start, end = span.get("startTimeUnixNano"), span.get("endTimeUnixNano")
                spans.append({"service": resource.get("service.name"), "name": span.get("name"), "kind": span.get("kind"),
                              "span_id": span.get("spanId"), "parent_span_id": span.get("parentSpanId"),
                              "duration_ms": (int(end)-int(start))/1e6 if start and end else None,
                              "status": span.get("status", {}), "attributes": attrs})
    return {"trace_id": trace_id, "spans": spans[:40], "truncated": len(spans)>40,
            "note": "Spans normalizados; atributos de SDK e payloads omitidos. Trace completo disponível no Tempo/Grafana."}

class Tools:
    def __init__(self, request: Investigation, incident_id="", emit_event=None):
        self.request = request
        self.incident_id = incident_id
        self.evidence: list[Evidence] = []
        self.calls = 0
        self.limits = []
        self.context_exhausted = False
        self.started = time.monotonic()
        self.emit_event = emit_event or (lambda kind, data: None)

    def consume(self):
        if self.calls >= settings.max_calls or time.monotonic() - self.started > settings.max_seconds:
            raise ValueError("Orçamento de investigação esgotado")
        self.calls += 1

    def add(self, kind, source, content):
        used = sum(len(e.model_dump_json()) for e in self.evidence)
        remaining = settings.max_context - used
        def mark_limit():
            self.context_exhausted = True
            if "context" not in self.limits:
                self.limits.append("context")
                self.emit_event("budget_limit", {"type": "context", "max_chars": settings.max_context})
        if remaining < 300:
            mark_limit()
            return None
        evidence = Evidence(id=f"E{len(self.evidence)+1:03d}", kind=kind, source=source,
                            content=content, observed_at=datetime.now(timezone.utc).isoformat())
        if len(evidence.model_dump_json()) > remaining:
            # Medir JSON final, inclusive escapes e envelope: caracteres brutos não bastam.
            raw = json.dumps(content, ensure_ascii=False)
            low, high = 0, len(raw)
            while low < high:
                mid = (low + high + 1) // 2
                evidence.content = {"truncated": True, "excerpt": raw[:mid]}
                if len(evidence.model_dump_json()) <= remaining:
                    low = mid
                else:
                    high = mid - 1
            evidence.content = {"truncated": True, "excerpt": raw[:low]}
            if len(evidence.model_dump_json()) > remaining:
                mark_limit()
                return None
            mark_limit()
        self.evidence.append(evidence)
        self.emit_event("evidence", {"id": evidence.id, "kind": kind, "source": source, "data": evidence.model_dump()})
        return evidence

    async def metric_snapshot(self, end=None):
        end = end or self.request.end.timestamp()
        window = min(60, max(10, int(self.request.end.timestamp()-self.request.start.timestamp())))
        queries = {
            "requests": 'sum by(service) (increase(http_server_requests_seconds_count{uri!~"/actuator.*|/internal.*"}[60s]))',
            "errors": 'sum by(service) (increase(http_server_requests_seconds_count{status=~"5..",uri!~"/actuator.*|/internal.*"}[60s]))',
            "pool_pressure": 'max_over_time(provider_pool_pending[60s])',
            "p95": 'histogram_quantile(0.95, sum by(le,service) (rate(http_server_requests_seconds_bucket{uri!~"/actuator.*|/internal.*"}[60s])))',
        }
        snapshot = {name: {"requests": None, "errors": None, "p95": None, "error_rate": None}
                    for name in DEPENDENCIES}
        missing = []
        for name, query in queries.items():
            self.consume()
            query = query.replace("[60s]", f"[{window}s]")
            try:
                data = await read_json(settings.prometheus_url + "/api/v1/query", {"query": query, "time": end})
                for item in data["data"]["result"]:
                    service = item["metric"].get("service")
                    if service in snapshot:
                        snapshot[service][name] = number(item["value"][1])
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                missing.append(f"{name}: {type(exc).__name__}")
        for value in snapshot.values():
            if value["requests"] is not None and value["requests"] > 0:
                # Sem série 5xx em um serviço saudável: nenhum erro observado.
                value["errors"] = value["errors"] or 0
                value["error_rate"] = value["errors"] / value["requests"]
        return {"window_seconds": window, "end": end, "services": snapshot, "missing": missing}

    async def consultar_metricas(self):
        value = await self.metric_snapshot()
        self.add("metrics", "Prometheus: predefined RED / 60s", value)
        return value

    async def dispatch(self, call: ToolCall):
        if self.context_exhausted:
            return
        if self.calls >= settings.max_calls:
            if "calls" not in self.limits:
                self.limits.append("calls")
                self.emit_event("budget_limit", {"type": "calls"})
            return
        self.consume()
        service = call.service
        try:
            if call.name == "buscar_logs":
                value = await read_json(settings.loki_url + "/loki/api/v1/query_range", {
                    "query": '{service="' + service + '"}', "start": int(self.request.start.timestamp()*1e9),
                    "end": int(self.request.end.timestamp()*1e9), "limit": settings.max_logs, "direction": "backward"})
                lines = []
                for stream in value["data"]["result"]:
                    for stamp, line in stream["values"]:
                        try:
                            entry = json.loads(line)
                            lines.append({k: entry[k] for k in ("@timestamp", "level", "service", "message", "trace_id", "span_id") if k in entry})
                        except ValueError:
                            lines.append({"message": line[:500]})
                self.add("logs", f"Loki:{service}", lines)
            elif call.name == "buscar_traces":
                value = await read_json(settings.tempo_url + "/api/search", {
                    "q": '{ resource.service.name = "' + service + '" }',
                    "start": int(self.request.start.timestamp()), "end": int(self.request.end.timestamp()), "limit": settings.max_traces})
                self.add("traces", f"Tempo:{service}", value)
            elif call.name == "consultar_trace":
                if not call.trace_id:
                    raise ValueError("trace_id obrigatório")
                known = json.dumps([e.model_dump() for e in self.evidence])
                if call.trace_id not in known:
                    raise ValueError("trace_id deve ter sido observado em evidência")
                value = await read_json(settings.tempo_url + "/api/traces/" + call.trace_id)
                self.add("trace", f"Tempo:trace/{call.trace_id}", compact_trace(value, call.trace_id))
            elif call.name == "consultar_dependencias":
                self.add("dependencies", "versioned topology", DEPENDENCIES)
            elif call.name == "consultar_runbook":
                self.add("runbook", "versioned runbook: payments-dependency", Path("/app/runbooks/payments-dependency.md").read_text()[:5000])
            elif call.name == "consultar_deploys":
                with Session() as session:
                    items = session.scalars(select(Deploy).where(Deploy.service.in_([service, *DEPENDENCIES[service]]),
                        Deploy.at >= self.request.start.timestamp()-3600, Deploy.at <= self.request.end.timestamp()).order_by(Deploy.at.desc()).limit(10)).all()
                    self.add("deploys", "deployment registry (temporal correlation only)", [
                        {"service": d.service, "version": d.version, "summary": d.summary, "at": d.at} for d in items])
            elif call.name == "consultar_incidentes":
                with Session() as session:
                    items = session.scalars(select(Incident).where(Incident.service == service,
                        Incident.id != self.incident_id).order_by(Incident.created_at.desc()).limit(3)).all()
                    self.add("history", "incident metadata", [{"id": i.id, "summary": i.report.get("summary", ""), "state": i.state} for i in items])
        except (httpx.HTTPError, ValueError, KeyError, OSError) as exc:
            self.add("missing", call.name, {"error": type(exc).__name__, "service": service})
