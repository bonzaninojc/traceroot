import { useEffect, useState } from "react";
import {
  Activity,
  Search,
  ShieldCheck,
  Terminal,
  RefreshCw,
  FileText,
  Check,
  Clock,
  CircleAlert,
  Minus,
  Loader2,
  Inbox,
} from "lucide-react";
import {
  buildFlow,
  buildDeliveries,
  type FlowIncident,
  type FlowDelivery,
  type StepStatus,
} from "./flow-model";

const icons = {
  registered: Activity,
  investigation: Search,
  approval: ShieldCheck,
  execution: Terminal,
  verification: RefreshCw,
  postmortem: FileText,
};
const states: Record<StepStatus, string> = {
  done: "Concluída",
  active: "Em andamento",
  waiting: "Aguardando",
  pending: "Pendente",
  blocked: "Revisar",
  error: "Falhou",
  skipped: "Não realizada",
};
const time = (value: number) =>
  new Date(value * 1000).toLocaleTimeString("pt-BR");
const elapsed = (seconds: number) =>
  seconds < 60
    ? `${Math.max(0, Math.floor(seconds))} s`
    : `${Math.floor(seconds / 60)} min ${Math.floor(seconds % 60)} s`;

function StateIcon({ status }: { status: StepStatus }) {
  const Icon =
    status === "done"
      ? Check
      : status === "error" || status === "blocked"
        ? CircleAlert
        : status === "active"
          ? Loader2
          : status === "skipped"
            ? Minus
            : Clock;
  return (
    <Icon
      size={14}
      className={status === "active" ? "flow-spinning" : undefined}
      aria-hidden="true"
    />
  );
}

export function FlowTracker({
  incident,
  deliveries,
  approvalMode,
  lastSyncedAt,
  syncFailed,
}: {
  incident: FlowIncident;
  deliveries: FlowDelivery[];
  approvalMode?: string;
  lastSyncedAt: number | null;
  syncFailed: boolean;
}) {
  const [now, setNow] = useState(Date.now() / 1000);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(timer);
  }, []);
  const flow = buildFlow(incident, now, approvalMode);
  const integrations = buildDeliveries(incident, deliveries, flow.proposalId);
  return (
    <section
      className="flow-tracker"
      aria-labelledby="flow-title"
      data-stale={syncFailed}
    >
      <div className="flow-heading">
        <div>
          <span className="flow-eyebrow">ACOMPANHAMENTO DO FLUXO</span>
          <h3 id="flow-title">{flow.headline}</h3>
        </div>
        <span className={"flow-summary-state flow-" + flow.tone}>
          <StateIcon status={flow.tone} />
          {flow.tone === "done"
            ? "Resultado disponível"
            : flow.tone === "waiting"
              ? flow.current === "approval"
                ? "Aguardando decisão"
                : "Aguardando processamento"
              : flow.tone === "blocked"
                ? "Atenção necessária"
                : states[flow.tone]}
        </span>
      </div>
      <p className="flow-description" role="status" aria-live="polite">
        {flow.description}
      </p>
      {syncFailed && (
        <div className="flow-stale" role="status">
          <CircleAlert size={15} />
          Atualização indisponível. Exibindo o último estado recebido
          {lastSyncedAt ? ` às ${time(lastSyncedAt)}` : ""}.
        </div>
      )}
      <ol className="flow-stages" aria-label="Etapas do fluxo do incidente">
        {flow.steps.map((step) => {
          const Icon = icons[step.id as keyof typeof icons];
          return (
            <li
              key={step.id}
              className={"flow-stage flow-" + step.status}
              aria-current={step.id === flow.current ? "step" : undefined}
            >
              <div className="flow-stage-top">
                <span className="flow-stage-icon">
                  <Icon size={17} aria-hidden="true" />
                </span>
                <span className="flow-stage-state">
                  <StateIcon status={step.status} />
                  {states[step.status]}
                </span>
              </div>
              <h4>{step.title}</h4>
              <p>{step.detail}</p>
              {step.at !== undefined && (
                <time dateTime={new Date(step.at * 1000).toISOString()}>
                  {time(step.at)}
                </time>
              )}
            </li>
          );
        })}
      </ol>
      {flow.remaining !== null && (
        <div className="flow-observation">
          <Activity size={16} />
          <span>
            {flow.remaining > 0 ? (
              <>
                <strong>{elapsed(flow.remaining)}</strong> restantes na janela
                de observação.
              </>
            ) : (
              <strong>Aguardando confirmação das métricas pelo backend.</strong>
            )}
            <small>O fim do contador não confirma recuperação.</small>
          </span>
        </div>
      )}
      <details
        className="flow-investigation"
        open={incident.state === "investigating" || incident.state === "failed"}
      >
        <summary>
          Etapas da investigação
          {flow.partial && (
            <span className="flow-partial">Coleta parcial registrada</span>
          )}
        </summary>
        <ol className="flow-substeps" aria-label="Etapas da investigação">
          {flow.investigationSteps.map((step) => (
            <li key={step.id} className={"flow-substep flow-" + step.status}>
              <StateIcon status={step.status} />
              <div>
                <strong>{step.title}</strong>
                <span>
                  {states[step.status]}
                  {step.at !== undefined ? ` · ${time(step.at)}` : ""}
                </span>
              </div>
            </li>
          ))}
        </ol>
      </details>
      <div className="flow-delivery-heading">
        <Inbox size={14} />
        <span>Últimas entregas das integrações</span>
        <small>Independentes da conclusão da investigação</small>
      </div>
      <div className="flow-deliveries">
        {integrations.map((delivery) => (
          <div
            className={"flow-delivery flow-" + delivery.status}
            key={delivery.channel}
            title={delivery.detail}
          >
            <div>
              <strong>
                {delivery.channel === "jira" ? "Jira" : "Telegram"}
              </strong>
              <span>
                <StateIcon status={delivery.status} />
                {delivery.label}
              </span>
            </div>
            <p>{delivery.detail}</p>
          </div>
        ))}
      </div>
      <div className="flow-sync">
        <span>Atualização automática a cada 4 s</span>
        {lastSyncedAt && <span>Última leitura: {time(lastSyncedAt)}</span>}
        {!syncFailed &&
          flow.currentStepAt !== undefined &&
          flow.tone === "active" && (
            <span>Etapa atual há {elapsed(now - flow.currentStepAt)}</span>
          )}
      </div>
    </section>
  );
}
