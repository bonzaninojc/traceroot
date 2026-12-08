/** Projeção de leitura do fluxo. Timestamps e resultados vêm do backend. */
export type StepStatus =
  | "done"
  | "active"
  | "waiting"
  | "pending"
  | "blocked"
  | "error"
  | "skipped";
export type FlowEvent = {
  id: number;
  kind: string;
  at: number;
  payload: unknown;
};
export type FlowProposal = {
  id: string;
  state: string;
  created_at: number;
  expires_at: number;
  observe_until: number | null;
  result: Record<string, unknown>;
};
export type FlowIncident = {
  id: string;
  state: string;
  created_at: number;
  error?: string | null;
  report: { conclusion?: string };
  events: FlowEvent[];
  proposals: FlowProposal[];
  postmortem: string;
  jira_key: string | null;
};
export type FlowDelivery = {
  id: number;
  incident_id: string;
  channel: string;
  state: string;
  payload: unknown;
  error: string | null;
  created_at: number;
};
export type FlowStep = {
  id: string;
  title: string;
  status: StepStatus;
  detail: string;
  at?: number;
};
export type DeliveryStatus = {
  channel: string;
  status: StepStatus;
  label: string;
  detail: string;
};

export function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}
const graphSteps = [
  ["collect", "Coleta inicial", "Consultando métricas e contexto do serviço."],
  ["plan", "Planejamento", "Definindo as próximas verificações."],
  ["gather", "Busca de evidências", "Consultando as fontes selecionadas."],
  [
    "compare",
    "Análise das hipóteses",
    "Preparando conclusões a partir das evidências.",
  ],
  [
    "validate",
    "Validação do relatório",
    "Conferindo estrutura, referências e coerência com métricas.",
  ],
] as const;

function attemptEvents(events: FlowEvent[]) {
  let boundary = -1;
  events.forEach((event, index) => {
    if (
      event.kind === "investigation_started" ||
      event.kind === "retry_requested"
    )
      boundary = index;
  });
  return boundary < 0 ? events : events.slice(boundary);
}

export function buildFlow(
  incident: FlowIncident,
  now: number,
  approvalMode?: string,
) {
  const ordered = [...incident.events].sort(
    (a, b) => a.at - b.at || a.id - b.id,
  );
  const attempt = attemptEvents(ordered);
  const boundary = attempt.find(
    (e) => e.kind === "retry_requested" || e.kind === "investigation_started",
  )?.at;
  const proposal = [...incident.proposals]
    .filter((p) => boundary === undefined || p.created_at >= boundary)
    .sort((a, b) => b.created_at - a.created_at)[0];
  const lastStep = [...attempt].reverse().find((e) => e.kind === "step");
  const lastStepName = object(lastStep?.payload).name;
  const lastIndex = graphSteps.findIndex(([id]) => id === lastStepName);
  const reportReady =
    attempt.some((e) => e.kind === "report_validated") ||
    (!["queued", "investigating", "failed"].includes(incident.state) &&
      Boolean(incident.report.conclusion));
  const failed = incident.state === "failed";
  const investigating = incident.state === "investigating";
  const queued = incident.state === "queued";
  const partial = attempt.some((e) => e.kind === "budget_limit");
  const investigationSteps: FlowStep[] = graphSteps.map(
    ([id, title, detail], index) => ({
      id,
      title,
      detail,
      status:
        reportReady || index < lastIndex
          ? "done"
          : index === lastIndex && failed
            ? "error"
            : index === lastIndex && investigating
              ? "active"
              : "pending",
      at: [...attempt]
        .reverse()
        .find((e) => e.kind === "step" && object(e.payload).name === id)?.at,
    }),
  );
  const created = ordered.find((e) => e.kind === "created");
  const origin = object(created?.payload).origin;
  const steps: FlowStep[] = [
    {
      id: "registered",
      title: "Incidente registrado",
      status: "done",
      at: incident.created_at,
      detail:
        origin === "prometheus-rule"
          ? "Detectado pela regra do Prometheus."
          : origin === "manual"
            ? "Investigação solicitada pelo operador."
            : "Registro persistido no histórico.",
    },
    {
      id: "investigation",
      title: "Investigação",
      status: failed
        ? "error"
        : reportReady
          ? "done"
          : queued
            ? "waiting"
            : "active",
      at:
        lastStep?.at ??
        attempt.find((e) => e.kind === "investigation_started")?.at,
      detail: failed
        ? "A investigação foi interrompida; consulte o erro registrado."
        : queued
          ? "Na fila, aguardando o início do processamento."
          : reportReady
            ? partial
              ? "Relatório validado com coleta parcial."
              : "Relatório e evidências persistidos."
            : lastIndex >= 0
              ? graphSteps[lastIndex][2]
              : "Aguardando a primeira etapa registrada.",
    },
    {
      id: "approval",
      title: "Proposta e aprovação",
      status: "pending",
      detail: "Disponível se houver uma ação recomendada.",
    },
    {
      id: "execution",
      title: "Ação no laboratório",
      status: "pending",
      detail: "Depende de uma proposta aprovada e aplicável.",
    },
    {
      id: "verification",
      title: "Verificação da recuperação",
      status: "pending",
      detail: "Métricas serão avaliadas após a ação.",
    },
    {
      id: "postmortem",
      title: "Rascunho de post-mortem",
      status: "pending",
      detail: "O rascunho será preparado após a investigação.",
    },
  ];
  let headline = queued ? "Investigação na fila" : "Investigação em andamento";
  let description = steps[1].detail;
  let tone: StepStatus = failed ? "error" : queued ? "waiting" : "active";
  let current = "investigation";
  let remaining: number | null = null;
  const step = (id: string) => steps.find((item) => item.id === id)!;
  const operationEvent = (kind: string) =>
    [...attempt]
      .reverse()
      .find(
        (e) =>
          e.kind === kind && object(e.payload).proposal_id === proposal?.id,
      );

  if (failed) {
    headline = "Investigação interrompida";
    description =
      incident.error || "Revise a falha e solicite uma nova investigação.";
    for (const id of ["approval", "execution", "verification", "postmortem"]) {
      Object.assign(step(id), {
        status: "skipped",
        detail: "Este ciclo parou antes desta etapa.",
      });
    }
  } else if (proposal) {
    const approval = step("approval"),
      execution = step("execution"),
      verification = step("verification");
    approval.at = proposal.created_at;
    const approved = operationEvent("approval");
    const started = operationEvent("execution_started");
    const result = operationEvent("execution_result");
    const observed = operationEvent("recovery_observed");
    const classification =
      typeof proposal.result.classification === "string"
        ? proposal.result.classification
        : "";
    const executionResult = object(proposal.result.execution);
    const executionConfirmed = executionResult.state === "executed";
    if (
      approved ||
      ["executing", "observing", "done", "unknown", "not_applicable"].includes(
        proposal.state,
      )
    ) {
      Object.assign(approval, {
        status: "done",
        detail: "Aprovação registrada para esta versão da proposta.",
        at: approved?.at,
      });
    }
    if (proposal.state === "pending") {
      current = "approval";
      const expired = proposal.expires_at < now;
      tone = expired ? "blocked" : "waiting";
      headline = expired
        ? "Prazo de aprovação encerrado"
        : "Aguardando sua aprovação";
      description = expired
        ? "Uma proposta expirada não autoriza execução. Crie uma nova versão para continuar."
        : approvalMode === "real"
          ? "Revise a proposta e use os botões no Telegram autorizado."
          : approvalMode === "local"
            ? "Revise a proposta e aprove ou rejeite pelo adaptador local."
            : "Revise a proposta no canal de aprovação configurado.";
      Object.assign(approval, {
        status: tone,
        detail: expired
          ? "Validade encerrada; aguardando confirmação de expiração do backend."
          : "Nenhuma ação foi autorizada ainda.",
      });
    } else if (["rejected", "expired", "superseded"].includes(proposal.state)) {
      tone = "blocked";
      current = "approval";
      headline =
        proposal.state === "rejected"
          ? "Proposta rejeitada"
          : proposal.state === "expired"
            ? "Proposta expirada"
            : "Proposta substituída";
      description =
        "Revise o incidente e crie outra proposta quando aplicável. Uma nova versão exige nova aprovação.";
      Object.assign(approval, {
        status: "blocked",
        detail: headline + "; este ciclo não autoriza uma ação.",
      });
      Object.assign(execution, {
        status: "skipped",
        detail: "Nenhuma execução autorizada por esta proposta.",
      });
      Object.assign(verification, {
        status: "skipped",
        detail: "Não há ação deste ciclo para verificar.",
      });
    } else if (proposal.state === "executing") {
      current = "execution";
      headline = started
        ? "Executando a ação aprovada"
        : "Ação aprovada, aguardando execução";
      description =
        "As pré-condições e as métricas atuais são revalidadas antes da troca.";
      Object.assign(execution, {
        status: "active",
        at: started?.at,
        detail: started
          ? "Execução iniciada; aguardando confirmação do executor."
          : "A aprovação foi persistida. O executor ainda não confirmou o início.",
      });
    } else if (proposal.state === "observing") {
      current = "verification";
      headline = "Observando a recuperação";
      description =
        "Mantenha o tráfego ativo. A recuperação depende das métricas e da confirmação da rota.";
      Object.assign(execution, {
        status: executionConfirmed ? "done" : "blocked",
        at: result?.at,
        detail: executionConfirmed
          ? "Troca confirmada pelo executor."
          : "Ainda não há confirmação de execução no resultado recebido.",
      });
      remaining =
        proposal.observe_until === null
          ? null
          : Math.max(0, Math.ceil(proposal.observe_until - now));
      Object.assign(verification, {
        status: "active",
        at: result?.at,
        detail:
          remaining === 0
            ? "Janela encerrada; aguardando avaliação das métricas pelo backend."
            : "Janela de observação em andamento.",
      });
    } else if (proposal.state === "done") {
      Object.assign(execution, {
        status: executionConfirmed ? "done" : "blocked",
        at: result?.at,
        detail: executionConfirmed
          ? "Execução confirmada no laboratório."
          : "Confirmação de execução indisponível no resultado.",
      });
      const outcomes: Record<string, string> = {
        recovered: "Recuperação observada",
        no_improvement: "Sem melhora observada",
        worsened: "Piora observada",
        inconclusive: "Resultado inconclusivo",
      };
      const healthy = classification === "recovered";
      tone = healthy
        ? "done"
        : classification === "worsened"
          ? "error"
          : "blocked";
      current = healthy ? "postmortem" : "verification";
      headline =
        outcomes[classification] ||
        "Ação concluída; resultado precisa de revisão";
      description = healthy
        ? "Revise o post-mortem e as tarefas preventivas. Recuperação não confirma causa raiz."
        : "Revise as métricas, os dados ausentes e as próximas verificações.";
      Object.assign(verification, {
        status: healthy ? "done" : tone,
        at: observed?.at,
        detail:
          outcomes[classification] ||
          "Não há classificação de recuperação disponível.",
      });
    } else if (["unknown", "not_applicable"].includes(proposal.state)) {
      tone = "blocked";
      current = "execution";
      headline =
        proposal.state === "unknown"
          ? "Resultado da execução desconhecido"
          : "Ação não aplicável";
      const executionResult = object(proposal.result.execution);
      const metrics = object(executionResult.metrics);
      const orders = object(object(metrics.services).orders);
      const noTraffic = executionResult.reason_code === "insufficient_requests" ||
        (!executionResult.reason_code && typeof orders.requests === "number" && orders.requests < 3);
      headline = proposal.state === "not_applicable" && noTraffic
        ? "Ação aprovada, mas sem tráfego para validar"
        : headline;
      description = proposal.state === "unknown"
        ? "Confira o estado do laboratório antes de qualquer nova ação. A escrita não foi repetida automaticamente."
        : noTraffic
          ? "Sua aprovação foi recebida. A carga terminou ou tem poucas amostras. No Laboratório, gere tráfego; aguarde novas métricas, clique em Criar nova proposta e aprove a nova versão no Telegram."
          : typeof executionResult.reason === "string"
            ? executionResult.reason
            : "As pré-condições não foram atendidas. Revise a proposta e os sinais atuais.";
      Object.assign(execution, {
        status: "blocked",
        at: result?.at,
        detail: proposal.state === "not_applicable" && noTraffic
          ? "Nenhuma troca executada: tráfego insuficiente no último minuto."
          : typeof executionResult.reason === "string" ? executionResult.reason : headline,
      });
      Object.assign(verification, {
        status: "skipped",
        detail: "Não é possível confirmar recuperação deste ciclo.",
      });
    }
  } else if (reportReady) {
    const insufficient = incident.report.conclusion === "insufficient_evidence";
    headline = insufficient
      ? "Investigação concluída com dados insuficientes"
      : "Investigação concluída sem ação proposta";
    description = insufficient
      ? "Colete os dados ausentes e solicite uma nova investigação."
      : "Consulte o relatório e revise o rascunho de post-mortem.";
    tone = insufficient ? "blocked" : "done";
    current = insufficient ? "investigation" : "postmortem";
    for (const id of ["approval", "execution", "verification"]) {
      Object.assign(step(id), {
        status: "skipped",
        detail: "O relatório deste ciclo não gerou uma proposta de ação.",
      });
    }
  }
  if (reportReady && incident.postmortem.trim()) {
    Object.assign(step("postmortem"), {
      status: "done",
      detail: "Rascunho disponível para revisão humana.",
    });
    if (
      proposal &&
      ["pending", "executing", "observing"].includes(proposal.state)
    ) {
      step("postmortem").status = "pending";
      step("postmortem").detail =
        "Rascunho inicial disponível; aguardando o resultado deste ciclo.";
    }
  }
  return {
    steps,
    investigationSteps,
    headline,
    description,
    tone,
    current,
    remaining,
    partial,
    currentStepAt: step(current).at,
    proposalId: proposal?.id,
  };
}

export function buildDeliveries(
  incident: FlowIncident,
  deliveries: FlowDelivery[],
  proposalId?: string,
): DeliveryStatus[] {
  const rows = deliveries
    .filter((d) => d.incident_id === incident.id)
    .sort((a, b) => b.id - a.id);
  return ["jira", "telegram"].map((channel) => {
    let row = rows.find((d) => d.channel === channel);
    if (channel === "telegram" && proposalId) {
      row = rows.find((d) => {
        const payload = object(d.payload);
        return (
          d.channel === channel &&
          (payload.proposal_id === proposalId ||
            object(object(object(payload.result).execution).routing)
              .lastOperation === proposalId)
        );
      });
    }
    if (!row)
      return {
        channel,
        status: "pending",
        label:
          channel === "jira" && incident.jira_key
            ? "Ticket já registrado"
            : "Sem entrega neste histórico",
        detail:
          channel === "jira" && incident.jira_key
            ? incident.jira_key
            : "O acompanhamento será atualizado quando houver uma entrega registrada.",
      };
    const states: Record<
      string,
      { status: StepStatus; label: string; detail: string }
    > = {
      sent: {
        status: "done",
        label: "Entregue ao adaptador",
        detail: "Entrega confirmada no histórico da integração.",
      },
      pending: {
        status: "waiting",
        label: "Na fila de envio",
        detail: "A entrega foi persistida e ainda aguarda processamento.",
      },
      sending: {
        status: "active",
        label: "Enviando",
        detail: "Envio iniciado; aguardando confirmação.",
      },
      ambiguous: {
        status: "blocked",
        label: "Requer reconciliação",
        detail:
          "O resultado do envio ficou incerto. Confira o destino antes de repetir.",
      },
    };
    return {
      channel,
      ...(states[row.state] || {
        status: "blocked" as StepStatus,
        label: "Estado não reconhecido",
        detail: "Consulte a caixa de integrações.",
      }),
    };
  });
}
