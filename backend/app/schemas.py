from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Service = Literal["orders", "payments", "provider"]
Mode = Literal["rules", "fixed", "tools"]

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Investigation(Strict):
    service: Service = "orders"
    start: datetime
    end: datetime
    mode: Mode = "tools"

    @model_validator(mode="after")
    def window(self):
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("Use horários com timezone")
        seconds = (self.end - self.start).total_seconds()
        if not 10 <= seconds <= 900 or self.end.timestamp() > datetime.now(timezone.utc).timestamp() + 5:
            raise ValueError("Intervalo deve ter 10–900 s e não estar no futuro")
        return self

class Evidence(Strict):
    id: str
    kind: Literal["metrics", "logs", "traces", "trace", "dependencies", "runbook", "deploys", "history", "missing"]
    source: str
    content: dict | list | str
    observed_at: str

class Hypothesis(Strict):
    component: Service
    statement: str = Field(max_length=1500)
    support: list[str] = Field(max_length=10)
    contradictions: list[str] = Field(max_length=10)
    status: Literal["supported", "possible", "insufficient"]

class Report(Strict):
    summary: str = Field(max_length=2000)
    impact: str = Field(max_length=1500)
    hypotheses: list[Hypothesis] = Field(max_length=5)
    missing_data: list[str] = Field(max_length=12)
    next_checks: list[str] = Field(max_length=10)
    suggested_action: Literal["switch_provider", "none"]
    limitations: list[str] = Field(min_length=1, max_length=12)
    conclusion: Literal["healthy", "dependency_degradation", "insufficient_evidence"]

class ToolCall(Strict):
    name: Literal["buscar_logs", "buscar_traces", "consultar_trace", "consultar_dependencias", "consultar_runbook", "consultar_deploys", "consultar_incidentes"]
    service: Service = "payments"
    trace_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

class ToolPlan(Strict):
    calls: list[ToolCall] = Field(max_length=5)

class Decision(Strict):
    version: str = Field(pattern=r"^[a-f0-9]{64}$")
    decision: Literal["approve", "reject"]

class DeployInput(Strict):
    service: Service
    version: str = Field(min_length=1, max_length=64)
    summary: str = Field(min_length=1, max_length=1000)

class PostmortemInput(Strict):
    text: str = Field(min_length=1, max_length=30000)

class TaskInput(Strict):
    client_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    summary: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)

class LabCommand(Strict):
    start_traffic: bool = False
    scenario: Literal["healthy", "slow-primary", "error-primary", "pool-saturation", "config-regression"]

class TrafficInput(Strict):
    seconds: int = Field(default=90, ge=5, le=300)
    workers: int = Field(default=4, ge=1, le=12)

class ReplayInput(Strict):
    request: Investigation
    evidence: list[Evidence] = Field(max_length=20)

    @model_validator(mode='after')
    def bounded(self):
        if sum(len(e.model_dump_json()) for e in self.evidence) > 18000:
            raise ValueError('Snapshot excede 18.000 caracteres')
        if len({e.id for e in self.evidence}) != len(self.evidence):
            raise ValueError('IDs de evidência duplicados')
        return self
