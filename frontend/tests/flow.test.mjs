import test from "node:test";
import assert from "node:assert/strict";
import { buildFlow, buildDeliveries } from "../src/flow-model.ts";

const event = (id, kind, at, payload = {}) => ({ id, kind, at, payload });
const initial = () => ({
  id: "incident-1",
  state: "queued",
  created_at: 1,
  error: null,
  report: {},
  events: [event(1, "created", 1, { origin: "manual" })],
  proposals: [],
  postmortem: "",
  jira_key: null,
});
const started = () => ({
  ...initial(),
  state: "investigating",
  events: [
    event(1, "investigation_started", 10),
    event(2, "step", 11, { name: "collect" }),
    event(3, "step", 12, { name: "plan" }),
    event(4, "step", 13, { name: "gather" }),
    event(5, "step", 14, { name: "compare" }),
  ],
});
const proposal = (
  id = "proposal-1",
  state = "pending",
  created_at = 20,
  result = {},
) => ({ id, state, created_at, expires_at: 200, observe_until: null, result });
const ready = () => ({
  ...started(),
  state: "awaiting_approval",
  report: { conclusion: "dependency_degradation" },
  events: [...started().events, event(6, "report_validated", 19)],
  proposals: [proposal()],
  postmortem: "Rascunho",
});
const stage = (flow, id) => flow.steps.find((s) => s.id === id);

test("fila não representa inferência iniciada", () => {
  const flow = buildFlow(initial(), 30);
  assert.equal(stage(flow, "registered").status, "done");
  assert.equal(stage(flow, "investigation").status, "waiting");
  assert.ok(flow.investigationSteps.every((s) => s.status === "pending"));
});

test("etapa atual usa o último evento, com as anteriores concluídas", () => {
  const flow = buildFlow(started(), 30);
  assert.equal(
    flow.investigationSteps.find((s) => s.id === "compare").status,
    "active",
  );
  assert.equal(
    flow.investigationSteps.find((s) => s.id === "gather").status,
    "done",
  );
  assert.equal(
    flow.investigationSteps.find((s) => s.id === "validate").status,
    "pending",
  );
  assert.equal(flow.currentStepAt, 14);
});

test("falha fica na etapa interrompida e não avança o fluxo", () => {
  const incident = started();
  incident.state = "failed";
  incident.error = "Timeout";
  incident.events = incident.events.slice(0, -1);
  const flow = buildFlow(incident, 40);
  assert.equal(
    flow.investigationSteps.find((s) => s.id === "gather").status,
    "error",
  );
  assert.equal(stage(flow, "approval").status, "skipped");
  assert.equal(flow.description, "Timeout");
});

test("aprovação pendente informa Telegram e não presume execução", () => {
  const flow = buildFlow(ready(), 30, "real");
  assert.equal(flow.current, "approval");
  assert.match(flow.description, /Telegram/);
  assert.equal(stage(flow, "execution").status, "pending");
});

test("proposta expirada bloqueia e não avança só pelo relógio", () => {
  const flow = buildFlow(ready(), 201, "real");
  assert.equal(flow.tone, "blocked");
  assert.match(flow.headline, /Prazo/);
  assert.equal(stage(flow, "execution").status, "pending");
});

test("nova proposta de reversão não herda aprovação e recuperação anteriores", () => {
  const incident = ready();
  incident.proposals = [
    proposal("new", "pending", 100),
    proposal("old", "done", 20, {
      classification: "recovered",
      execution: { state: "executed" },
    }),
  ];
  incident.events.push(
    event(7, "approval", 25, { proposal_id: "old" }),
    event(8, "recovery_observed", 70, { proposal_id: "old" }),
  );
  const flow = buildFlow(incident, 110, "real");
  assert.equal(flow.proposalId, "new");
  assert.equal(stage(flow, "approval").status, "waiting");
  assert.equal(stage(flow, "execution").status, "pending");
  assert.equal(stage(flow, "verification").status, "pending");
});

test("rejeição não significa execução concluída", () => {
  const incident = ready();
  incident.state = "needs_review";
  incident.proposals = [proposal("p", "rejected")];
  const flow = buildFlow(incident, 40);
  assert.equal(stage(flow, "approval").status, "blocked");
  assert.equal(stage(flow, "execution").status, "skipped");
  assert.equal(flow.headline, "Proposta rejeitada");
});

test("aprovação registrada pode ainda aguardar início do executor", () => {
  const incident = ready();
  incident.state = "executing";
  incident.proposals = [proposal("p", "executing")];
  const flow = buildFlow(incident, 40);
  assert.equal(stage(flow, "approval").status, "done");
  assert.equal(stage(flow, "execution").status, "active");
  assert.match(flow.headline, /aguardando execução/);
});

test("fim da janela não é confirmação automática de recuperação", () => {
  const incident = ready();
  incident.state = "observing";
  incident.proposals = [
    {
      ...proposal("p", "observing", 20, { execution: { state: "executed" } }),
      observe_until: 50,
    },
  ];
  const flow = buildFlow(incident, 51);
  assert.equal(flow.remaining, 0);
  assert.equal(stage(flow, "verification").status, "active");
  assert.match(stage(flow, "verification").detail, /aguardando avaliação/);
});

for (const [classification, status] of [
  ["recovered", "done"],
  ["inconclusive", "blocked"],
  ["no_improvement", "blocked"],
  ["worsened", "error"],
]) {
  test(`resultado ${classification} preserva sua classificação`, () => {
    const incident = ready();
    incident.state =
      classification === "recovered" ? "recovered" : "needs_review";
    incident.proposals = [
      proposal("p", "done", 20, {
        classification,
        execution: { state: "executed" },
      }),
    ];
    const flow = buildFlow(incident, 100);
    assert.equal(stage(flow, "verification").status, status);
    assert.equal(flow.tone, status);
    assert.equal(stage(flow, "execution").status, "done");
  });
}

test("escrita desconhecida exige revisão, sem afirmar que não foi executada", () => {
  const incident = ready();
  incident.state = "needs_review";
  incident.proposals = [proposal("p", "unknown")];
  const flow = buildFlow(incident, 40);
  assert.match(flow.headline, /desconhecido/);
  assert.equal(stage(flow, "execution").status, "blocked");
  assert.equal(stage(flow, "verification").status, "skipped");
});

test("investigação sem ação não vira recuperação de incidente", () => {
  const incident = ready();
  incident.state = "investigated";
  incident.report.conclusion = "healthy";
  incident.proposals = [];
  const flow = buildFlow(incident, 40);
  assert.equal(flow.headline, "Investigação concluída sem ação proposta");
  assert.equal(stage(flow, "execution").status, "skipped");
  assert.equal(stage(flow, "postmortem").status, "done");
});

test("dados insuficientes mantêm a necessidade de revisão", () => {
  const incident = ready();
  incident.state = "investigated";
  incident.report.conclusion = "insufficient_evidence";
  incident.proposals = [];
  assert.equal(buildFlow(incident, 40).tone, "blocked");
});

test("nova investigação não reutiliza resultado ou proposta do ciclo anterior", () => {
  const incident = ready();
  incident.state = "queued";
  incident.events.push(event(8, "retry_requested", 100));
  const flow = buildFlow(incident, 110);
  assert.equal(flow.proposalId, undefined);
  assert.equal(stage(flow, "investigation").status, "waiting");
  assert.ok(flow.investigationSteps.every((s) => s.status === "pending"));
});

test("falha da integração não altera a conclusão da investigação", () => {
  const incident = ready();
  const rows = [
    {
      id: 2,
      incident_id: incident.id,
      channel: "jira",
      state: "ambiguous",
      payload: {},
      error: "HTTPStatusError",
      created_at: 22,
    },
  ];
  assert.equal(buildDeliveries(incident, rows)[0].status, "blocked");
  assert.equal(stage(buildFlow(incident, 30), "investigation").status, "done");
});

test("entrega antiga não confirma a notificação de uma nova proposta", () => {
  const incident = ready();
  const row = (id, state, pid) => ({
    id,
    incident_id: incident.id,
    channel: "telegram",
    state,
    payload: { proposal_id: pid },
    error: null,
    created_at: id,
  });
  const deliveries = buildDeliveries(
    incident,
    [row(3, "sent", "old"), row(2, "pending", "new")],
    "new",
  );
  assert.equal(
    deliveries.find((d) => d.channel === "telegram").status,
    "waiting",
  );
});

test('rascunho inicial não antecipa a finalização do ciclo de ação', () => {
  const flow = buildFlow(ready(), 30, 'real');
  assert.equal(stage(flow, 'postmortem').status, 'pending');
  assert.match(stage(flow, 'postmortem').detail, /Rascunho inicial/);
});

test("aprovação sem tráfego explica bloqueio e como retomar, inclusive histórico antigo", () => {
  const i = ready();
  i.state = "needs_review";
  i.proposals = [proposal("proposal-1", "not_applicable", 20, {
    execution: { state: "not_applicable", metrics: { services: { orders: { requests: 0 } } } },
  })];
  i.events.push(event(7, "approval", 22, { proposal_id: "proposal-1" }));
  const flow = buildFlow(i, 30);
  assert.match(flow.headline, /sem tráfego/);
  assert.match(flow.description, /nova proposta/);
  assert.match(stage(flow, "execution").detail, /Nenhuma troca executada/);
  assert.equal(stage(flow, "verification").status, "skipped");
});
