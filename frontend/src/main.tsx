import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  GitBranch,
  FlaskConical,
  Inbox,
  Search,
  Plus,
  ArrowUpRight,
  Check,
  X,
  ShieldCheck,
  Clock,
  RefreshCw,
  FileText,
  Terminal,
  ChevronDown,
  KeyRound,
  CircleAlert,
  ExternalLink,
  Radio,
  Network,
  Layers3,
} from "lucide-react";
import "./style.css";
import { FlowTracker } from "./FlowTracker";

type Incident = {
  id: string;
  title: string;
  service: string;
  state: string;
  created_at: number;
  jira_key: string | null;
  error?: string;
};
type Evidence = {
  id: string;
  kind: string;
  source: string;
  content: unknown;
  observed_at: string;
};
type Proposal = {
  id: string;
  version: string;
  state: string;
  spec: {
    action: string;
    parameters: { expected: string; target: string };
    scope: string;
    expected_effect: string;
    rollback: string;
  };
  created_at: number;
  expires_at: number;
  observe_until: number | null;
  result: Record<string, unknown>;
};
type Hypothesis = {
  component: string;
  statement: string;
  status: string;
  support: string[];
  contradictions: string[];
};
type Detail = Incident & {
  report: {
    summary?: string;
    impact?: string;
    hypotheses?: Hypothesis[];
    missing_data?: string[];
    next_checks?: string[];
    limitations?: string[];
    conclusion?: string;
  };
  evidence: Evidence[];
  events: { id: number; kind: string; at: number; payload: unknown }[];
  proposals: Proposal[];
  postmortem: string;
  usage: Record<string, unknown>;
  tasks: { id: string; summary: string; jira_key: string | null }[];
};
type Config = {
  llm: string;
  model: string;
  ollama: { reachable: boolean; model_available: boolean };
  jira: string;
  telegram: string;
  dependencies: Record<string, string[]>;
  observation_seconds: number;
};
type Message = {
  id: number;
  incident_id: string;
  channel: string;
  state: string;
  payload: unknown;
  error: string | null;
  created_at: number;
};
const labels: Record<string, string> = {
  queued: "Na fila",
  investigating: "Investigando",
  awaiting_approval: "Aguardando aprovação",
  executing: "Executando",
  observing: "Observando",
  recovered: "Recuperado",
  investigated: "Investigado",
  needs_review: "Revisão necessária",
  failed: "Falha",
  pending: "Pendente",
  done: "Concluído",
  expired: "Expirada",
  rejected: "Rejeitada",
  superseded: "Substituída",
  unknown: "Resultado desconhecido",
  running: "Em execução",
  idle: "Parado",
  stopped: "Interrompido",
  complete: "Concluído",
  not_applicable: "Não aplicável",
  sent: "Entregue",
  ambiguous: "Reconciliar",
  sending: "Enviando",
  supported: "Sustentada",
  possible: "Possível",
  insufficient: "Insuficiente",
};
const names: Record<string, string> = {
  created: "Incidente registrado",
  budget_limit: "Limite de coleta atingido",
  postmortem_update_available:
    "Novo rascunho disponível; edição humana preservada",
  preventive_task_reviewed: "Tarefa preventiva revisada",
  investigation_started: "Investigação iniciada",
  step: "Etapa de investigação",
  evidence: "Evidência coletada",
  report_validated: "Relatório validado",
  proposal_created: "Proposta criada",
  approval: "Aprovação registrada",
  rejection: "Proposta rejeitada",
  execution_started: "Execução iniciada",
  execution_result: "Resultado da execução",
  recovery_observed: "Recuperação avaliada",
  integration_delivered: "Integração atualizada",
  integration_failed: "Integração precisa de revisão",
  investigation_failed: "Investigação interrompida",
  proposal_expired: "Proposta expirada",
  postmortem_edited: "Post-mortem salvo",
};
const date = (n: number) =>
  new Date(n * 1000).toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
function Badge({ state }: { state: string }) {
  return <span className={"badge " + state}>{labels[state] || state}</span>;
}
async function api<T>(
  path: string,
  body?: unknown,
  method?: string,
): Promise<T> {
  const response = await fetch("/api" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: {
      "Content-Type": "application/json",
      "X-TraceRoot-Key":
        localStorage.getItem("traceroot-key") || "traceroot-local-api",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const data = await response
      .json()
      .catch(() => ({ detail: "Resposta inválida" }));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail),
    );
  }
  return response.json();
}
function App() {
  const [page, setPage] = useState("incidents"),
    [items, setItems] = useState<Incident[]>([]),
    [config, setConfig] = useState<Config | null>(null),
    [selected, setSelected] = useState<string | null>(
      location.hash.slice(1) || null,
    ),
    [detail, setDetail] = useState<Detail | null>(null),
    [messages, setMessages] = useState<Message[]>([]),
    [detailSyncedAt, setDetailSyncedAt] = useState<number | null>(null),
    [detailSyncFailed, setDetailSyncFailed] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(true),
    [query, setQuery] = useState(""),
    [create, setCreate] = useState(false),
    [mode, setMode] = useState("tools"),
    [service, setService] = useState("orders"),
    [activeEvidence, setActiveEvidence] = useState<string | null>(null),
    [tab, setTab] = useState("investigation"),
    [draft, setDraft] = useState(""),
    [dirty, setDirty] = useState(false),
    [lab, setLab] = useState<{
      routing: { provider: string };
      control: { delayMs: number; error: boolean };
      traffic: { state: string; requests: number; errors: number };
      detector?: {
        enabled: boolean;
        active?: boolean;
        handled?: boolean;
        incident_id?: string | null;
        blocked_by?: string | null;
        checked_at?: number;
        error?: string | null;
      };
    } | null>(null),
    [scenario, setScenario] = useState("slow-primary"),
    [taskTitle, setTaskTitle] = useState(""),
    [taskDescription, setTaskDescription] = useState(""),
    [notice, setNotice] = useState("");
  const currentSelection = useRef(selected);
  currentSelection.current = selected;
  async function load() {
    try {
      const [list, cfg] = await Promise.all([
        api<Incident[]>("/incidents?q=" + encodeURIComponent(query)),
        api<Config>("/config"),
      ]);
      setItems(list);
      setConfig(cfg);
      if (selected) {
        const [d, deliveries] = await Promise.all([
          api<Detail>("/incidents/" + selected),
          api<Message[]>("/messages"),
        ]);
        if (currentSelection.current === selected) {
          setDetail(d);
          setMessages(deliveries);
          setDetailSyncedAt(Date.now() / 1000);
          setDetailSyncFailed(false);
          if (!dirty) setDraft(d.postmortem);
        }
      }
      if (page === "inbox") setMessages(await api<Message[]>("/messages"));
      if (page === "lab") setLab(await api("/lab"));
    } catch (e) {
      setError((e as Error).message);
      if (selected && currentSelection.current === selected)
        setDetailSyncFailed(true);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [selected, query, page, dirty]);
  function askKey() {
    const key = prompt("Chave local da API (TRACEROOT_API_KEY)");
    if (key) {
      localStorage.setItem("traceroot-key", key);
      load();
    }
  }
  function pick(id: string) {
    currentSelection.current = id;
    setSelected(id);
    location.hash = id;
    setDetail(null);
    setDetailSyncedAt(null);
    setDetailSyncFailed(false);
    setDirty(false);
    setTab("investigation");
    setPage("incidents");
  }
  async function action(
    fn: () => Promise<unknown>,
    success = "Operação registrada",
  ) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await fn();
      await load();
      setNotice(success);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function request() {
    const end = new Date();
    return {
      service,
      mode,
      start: new Date(end.getTime() - 180000).toISOString(),
      end: end.toISOString(),
    };
  }
  async function investigate() {
    await action(async () => {
      const result = await api<{ id: string }>("/incidents", request());
      setCreate(false);
      pick(result.id);
    }, "Investigação enfileirada");
  }
  const pending = items.filter((i) => i.state === "awaiting_approval").length;
  const current = items.filter((i) =>
    ["queued", "investigating", "executing", "observing"].includes(i.state),
  ).length;
  const healthy = items.filter((i) => i.state === "recovered").length;
  const olReady = config?.ollama.reachable && config?.ollama.model_available;
  const evidence = (id: string) => {
    setActiveEvidence(id);
    setTab("evidence");
    setTimeout(
      () =>
        document
          .getElementById("evidence-" + id)
          ?.scrollIntoView({ behavior: "smooth", block: "center" }),
      50,
    );
  };
  const latest = detail?.proposals[0];
  return (
    <div className="shell">
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={() => {
            setSelected(null);
            setPage("incidents");
          }}
        >
          <div className="brandmark">
            <GitBranch size={24} />
          </div>
          TraceRoot<span className="beta">LAB</span>
        </a>
        <div className="workspace">
          <div className="avatar">TR</div>
          <div>
            Local workspace<small>Engenharia de confiabilidade</small>
          </div>
          <ChevronDown size={14} />
        </div>
        <div className="nav-label">OPERAÇÃO</div>
        <nav>
          {[
            ["incidents", "Incidentes", Activity],
            ["inbox", "Aprovações e integrações", Inbox],
            ["lab", "Laboratório", FlaskConical],
          ].map(([id, title, Icon]) => (
            <button
              key={id as string}
              aria-label={title as string}
              title={title as string}
              className={page === id ? "nav active" : "nav"}
              onClick={() => setPage(id as string)}
            >
              {React.createElement(Icon as typeof Activity, { size: 18 })}
              <span>{title as string}</span>
              {id === "incidents" && <b>{items.length}</b>}
              {id === "inbox" && pending > 0 && <b>{pending}</b>}
            </button>
          ))}
        </nav>
        <div className="nav-label second">EXPLORAR</div>
        <a
          className="nav"
          href="http://127.0.0.1:3300/d/traceroot-lab"
          target="_blank"
          rel="noreferrer"
        >
          <Layers3 size={18} />
          Grafana
          <ExternalLink size={13} />
        </a>
        <a
          className="nav"
          href="http://127.0.0.1:18000/docs"
          target="_blank"
          rel="noreferrer"
        >
          <Terminal size={18} />
          API Explorer
          <ExternalLink size={13} />
        </a>
        <div className="sidebar-bottom">
          <div className="local-note">
            <ShieldCheck size={18} />
            <span>
              Ambiente isolado<small>Ações limitadas ao laboratório</small>
            </span>
          </div>
          <button className="nav" onClick={askKey}>
            <KeyRound size={16} />
            Chave da API
          </button>
          <div className="profile">
            <span className="profile-dot">OP</span>
            <div>
              Operador local<small>TraceRoot / v0.2</small>
            </div>
          </div>
        </div>
      </aside>
      <main>
        <header className="topbar">
          <span>
            Workspace <span className="slash">/</span>{" "}
            <strong>
              {page === "lab"
                ? "Laboratório"
                : page === "inbox"
                  ? "Aprovações e integrações"
                  : "Incidentes"}
            </strong>
          </span>
          <div className="top-right">
            <span className="environment">LOCAL</span>
            <span className={"model-state " + (olReady ? "ready" : "")}>
              <span className="dot" />
              {config?.llm === "local"
                ? "Regras · sem IA"
                : olReady
                  ? "Ollama conectado"
                  : "Ollama indisponível"}
            </span>
            <button
              className="icon-btn"
              title="Configurar chave local"
              aria-label="Configurar chave local"
              onClick={askKey}
            >
              <KeyRound size={16} />
            </button>
            <button className="icon-btn" title="Atualizar" onClick={load}>
              <RefreshCw size={16} />
            </button>
          </div>
        </header>
        <div className="content">
          {error && (
            <div className="alert">
              <CircleAlert size={17} />
              {error}
              <button onClick={() => setError("")} aria-label="Fechar erro">
                <X size={16} />
              </button>
            </div>
          )}
          {notice && (
            <div className="notice">
              <Check size={16} />
              {notice}
              <button onClick={() => setNotice("")} aria-label="Fechar aviso">
                <X size={16} />
              </button>
            </div>
          )}
          {page === "incidents" && (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">
                    INVESTIGAÇÃO ORIENTADA POR EVIDÊNCIAS
                  </div>
                  <h1>Central de incidentes</h1>
                  <p>
                    Do primeiro sinal à recuperação. Cada decisão deixa um
                    rastro.
                  </p>
                </div>
                <button className="primary" onClick={() => setCreate(true)}>
                  <Plus size={17} />
                  Nova investigação
                </button>
              </div>
              <div className="stats">
                <div>
                  <span>Incidentes registrados</span>
                  <strong>
                    {items.length}
                    <Activity size={21} />
                  </strong>
                  <small>Histórico persistido no PostgreSQL</small>
                </div>
                <div>
                  <span>Em investigação ou execução</span>
                  <strong>
                    {current}
                    <Radio size={21} />
                  </strong>
                  <small>Estado atualizado a cada 4 segundos</small>
                </div>
                <div>
                  <span>Aguardando aprovação</span>
                  <strong>
                    {pending}
                    <ShieldCheck size={21} />
                  </strong>
                  <small>Sem aprovação, nenhuma ação</small>
                </div>
                <div>
                  <span>Recuperação observada</span>
                  <strong className="lime">
                    {healthy}
                    <Check size={21} />
                  </strong>
                  <small>Recuperação não confirma causa</small>
                </div>
              </div>
              <div className="incidents-layout">
                <section className="incident-list panel">
                  <div className="panel-header">
                    <h2>
                      Incidentes <span className="count">{items.length}</span>
                    </h2>
                  </div>
                  <label className="search">
                    <Search size={16} />
                    <input
                      placeholder="Buscar no histórico…"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                    />
                  </label>
                  {loading ? (
                    <div className="empty">Carregando incidentes…</div>
                  ) : !items.length ? (
                    <div className="empty">
                      <Activity size={30} />
                      <h3>Nenhum incidente registrado</h3>
                      <p>
                        Gere tráfego no laboratório ou inicie uma investigação.
                      </p>
                      <button
                        className="secondary"
                        onClick={() => setPage("lab")}
                      >
                        Abrir laboratório
                      </button>
                    </div>
                  ) : (
                    items.map((i) => (
                      <button
                        key={i.id}
                        className={
                          "incident-row " +
                          (selected === i.id ? "selected" : "")
                        }
                        onClick={() => pick(i.id)}
                      >
                        <div className="row-meta">
                          <code>TR-{i.id.slice(0, 6).toUpperCase()}</code>
                          <time>{date(i.created_at)}</time>
                        </div>
                        <h3>{i.title}</h3>
                        <div className="row-bottom">
                          <span className="service">
                            <span className="square" />
                            {i.service}
                          </span>
                          <Badge state={i.state} />
                        </div>
                      </button>
                    ))
                  )}
                </section>
                <section className="detail panel">
                  {!selected ? (
                    <div className="empty selection">
                      <div className="selection-icon">
                        <GitBranch size={34} />
                      </div>
                      <h2>Cada hipótese precisa de evidências.</h2>
                      <p>
                        Selecione um incidente para acompanhar a investigação,
                        <br />
                        inspecionar os sinais e revisar uma proposta de ação.
                      </p>
                      <div className="mini-flow">
                        <span>Logs</span>
                        <span>Métricas</span>
                        <span>Traces</span>
                      </div>
                    </div>
                  ) : !detail ? (
                    <div className="empty">Carregando investigação…</div>
                  ) : (
                    <>
                      <div className="detail-heading">
                        <div className="detail-id">
                          <code>TR-{detail.id.slice(0, 6).toUpperCase()}</code>
                          <Badge state={detail.state} />
                        </div>
                        <h2>{detail.title}</h2>
                        <div className="detail-sub">
                          <span>{detail.service}</span>
                          <span>
                            <Clock size={13} />
                            {date(detail.created_at)}
                          </span>
                          {detail.jira_key && (
                            <span className="ticket">
                              {detail.jira_key}{" "}
                              {config?.jira === "local" ? "· simulado" : ""}
                            </span>
                          )}
                        </div>
                      </div>
                      <FlowTracker
                        incident={detail}
                        deliveries={messages}
                        approvalMode={config?.telegram}
                        lastSyncedAt={detailSyncedAt}
                        syncFailed={detailSyncFailed}
                      />
                      {detail.error && (
                        <div className="inline-error">
                          <CircleAlert size={16} />
                          {detail.error}
                          <button
                            disabled={busy}
                            className="text-btn"
                            onClick={() =>
                              action(() =>
                                api("/incidents/" + detail.id + "/retry", {
                                  ...request(),
                                  service: detail.service,
                                }),
                              )
                            }
                          >
                            Tentar novamente
                          </button>
                        </div>
                      )}
                      <div className="tabs">
                        {[
                          ["investigation", "Investigação"],
                          ["evidence", "Evidências", detail.evidence.length],
                          ["timeline", "Linha do tempo"],
                          ["postmortem", "Post-mortem"],
                        ].map(([id, title, count]) => (
                          <button
                            className={tab === id ? "active" : ""}
                            key={id}
                            onClick={() => setTab(id as string)}
                          >
                            {title}
                            {count !== undefined && <b>{count}</b>}
                          </button>
                        ))}
                      </div>
                      <div className="detail-body">
                        {tab === "investigation" && (
                          <>
                            <div className="section-label">
                              <Network size={15} />
                              CAMINHO DA REQUISIÇÃO
                            </div>
                            <div className="dependency-map">
                              {["orders", "payments", "provider"].map(
                                (s, i) => (
                                  <React.Fragment key={s}>
                                    {i > 0 && <div className="connector" />}
                                    <div
                                      className={
                                        "service-node " +
                                        (detail.report.hypotheses?.some(
                                          (h) => h.component === s,
                                        )
                                          ? "affected"
                                          : "")
                                      }
                                    >
                                      <Layers3 size={18} />
                                      <span>{s}</span>
                                      <small>
                                        {i === 0
                                          ? "Entrada"
                                          : i === 1
                                            ? "Pagamento"
                                            : "Dependência"}
                                      </small>
                                    </div>
                                  </React.Fragment>
                                ),
                              )}
                            </div>
                            <p className="map-note">
                              Topologia versionada. Destaque indica componente
                              sob hipótese.
                            </p>
                            {detail.report.summary ? (
                              <>
                                <div className="report-summary">
                                  <div className="section-label">
                                    IMPACTO OBSERVADO
                                  </div>
                                  <p>{detail.report.impact}</p>
                                </div>
                                <div className="section-title">
                                  <h3>Hipóteses da investigação</h3>
                                  <span>Conclusões revisáveis</span>
                                </div>
                                {detail.report.hypotheses?.length ? (
                                  detail.report.hypotheses.map((h, i) => (
                                    <div className="hypothesis" key={i}>
                                      <div className="hypothesis-top">
                                        <span className="rank">{i + 1}</span>
                                        <strong>{h.component}</strong>
                                        <Badge state={h.status} />
                                      </div>
                                      <p>{h.statement}</p>
                                      <div className="evidence-refs">
                                        <span>Suporte</span>
                                        {h.support.map((id) => (
                                          <button
                                            key={id}
                                            onClick={() => evidence(id)}
                                          >
                                            {id}
                                          </button>
                                        ))}
                                        {!h.support.length && (
                                          <small>Sem evidência citada</small>
                                        )}
                                      </div>
                                      <div className="contradictions">
                                        Contradições:{" "}
                                        {h.contradictions.length
                                          ? h.contradictions.map((id) => (
                                              <button
                                                className="text-btn"
                                                key={id}
                                                onClick={() => evidence(id)}
                                              >
                                                {id}
                                              </button>
                                            ))
                                          : "nenhuma citada; isso não confirma a hipótese"}
                                      </div>
                                    </div>
                                  ))
                                ) : (
                                  <p className="muted">
                                    Nenhuma hipótese sustentada para esta
                                    janela.
                                  </p>
                                )}
                                {latest && (
                                  <div className="action-card">
                                    <div className="action-heading">
                                      <ShieldCheck size={20} />
                                      <h3>Proposta de ação</h3>
                                      <Badge state={latest.state} />
                                    </div>
                                    <p className="action-exact">
                                      Trocar provedor{" "}
                                      <code>
                                        {latest.spec.parameters.expected}
                                      </code>{" "}
                                      por{" "}
                                      <code>
                                        {latest.spec.parameters.target}
                                      </code>
                                    </p>
                                    <dl>
                                      <dt>Alvo</dt>
                                      <dd>payments · {latest.spec.scope}</dd>
                                      <dt>Efeito esperado</dt>
                                      <dd>{latest.spec.expected_effect}</dd>
                                      <dt>Reversão</dt>
                                      <dd>{latest.spec.rollback}</dd>
                                      <dt>Validade</dt>
                                      <dd>{date(latest.expires_at)}</dd>
                                      <dt>Versão imutável</dt>
                                      <dd
                                        className="hash"
                                        title={latest.version}
                                      >
                                        {latest.version.slice(0, 24)}…
                                      </dd>
                                    </dl>
                                    {latest.state === "pending" &&
                                      (config?.telegram === "local" ? (
                                        <>
                                          <div className="simulation">
                                            Telegram local · clique simula o
                                            operador autorizado
                                          </div>
                                          <div className="buttons">
                                            <button
                                              className="primary"
                                              disabled={
                                                busy ||
                                                latest.expires_at <
                                                  Date.now() / 1000
                                              }
                                              onClick={() =>
                                                action(
                                                  () =>
                                                    api(
                                                      "/proposals/" +
                                                        latest.id +
                                                        "/decision",
                                                      {
                                                        version: latest.version,
                                                        decision: "approve",
                                                      },
                                                    ),
                                                  "Aprovação registrada. Acompanhe a execução.",
                                                )
                                              }
                                            >
                                              <Check size={16} />
                                              Aprovar e executar
                                            </button>
                                            <button
                                              className="secondary"
                                              disabled={busy}
                                              onClick={() =>
                                                action(() =>
                                                  api(
                                                    "/proposals/" +
                                                      latest.id +
                                                      "/decision",
                                                    {
                                                      version: latest.version,
                                                      decision: "reject",
                                                    },
                                                  ),
                                                )
                                              }
                                            >
                                              <X size={16} />
                                              Rejeitar
                                            </button>
                                          </div>
                                        </>
                                      ) : (
                                        <p>
                                          Aprove pelos botões no Telegram
                                          autorizado.
                                        </p>
                                      ))}
                                    {latest.state === "observing" && (
                                      <div className="observation">
                                        <Activity size={16} />
                                        Observando métricas até{" "}
                                        {latest.observe_until &&
                                          date(latest.observe_until)}
                                        . Mantenha o tráfego ativo.
                                      </div>
                                    )}
                                    {Object.keys(latest.result).length > 0 && (
                                      <details>
                                        <summary>Resultado e métricas</summary>
                                        <pre>
                                          {JSON.stringify(
                                            latest.result,
                                            null,
                                            2,
                                          )}
                                        </pre>
                                      </details>
                                    )}
                                    {[
                                      "done",
                                      "expired",
                                      "rejected",
                                      "unknown",
                                      "superseded",
                                      "not_applicable",
                                    ].includes(latest.state) && (
                                      <button
                                        className="secondary"
                                        disabled={busy}
                                        onClick={() =>
                                          action(
                                            () =>
                                              api(
                                                "/incidents/" +
                                                  detail.id +
                                                  "/proposals?target=" +
                                                  (latest.state === "done" &&
                                                  latest.spec.parameters
                                                    .target === "alternate"
                                                    ? "primary"
                                                    : "alternate"),
                                                {},
                                              ),
                                            "Nova proposta criada; é necessária uma nova aprovação",
                                          )
                                        }
                                      >
                                        {latest.state === "done"
                                          ? "Propor reversão"
                                          : "Criar nova proposta"}
                                      </button>
                                    )}
                                  </div>
                                )}
                                <div className="two-col">
                                  <div>
                                    <h3>Dados ausentes</h3>
                                    <ul>
                                      {detail.report.missing_data?.map(
                                        (s, i) => (
                                          <li key={i}>{s}</li>
                                        ),
                                      )}
                                    </ul>
                                  </div>
                                  <div>
                                    <h3>Próximas verificações</h3>
                                    <ul>
                                      {detail.report.next_checks?.map(
                                        (s, i) => (
                                          <li key={i}>{s}</li>
                                        ),
                                      )}
                                    </ul>
                                  </div>
                                </div>
                                <div className="limitations">
                                  <CircleAlert size={17} />
                                  <div>
                                    <strong>Limites da conclusão</strong>
                                    {detail.report.limitations?.map((s, i) => (
                                      <p key={i}>{s}</p>
                                    ))}
                                  </div>
                                </div>
                                <details className="usage">
                                  <summary>
                                    Execução e consumo do modelo
                                  </summary>
                                  <pre>
                                    {JSON.stringify(detail.usage, null, 2)}
                                  </pre>
                                </details>
                              </>
                            ) : (
                              <div className="empty small">
                                <Activity
                                  className={
                                    detail.state === "investigating"
                                      ? "pulse"
                                      : ""
                                  }
                                />
                                <h3>
                                  {detail.state === "failed"
                                    ? "Não foi possível concluir"
                                    : "A investigação está em andamento"}
                                </h3>
                                <p>
                                  {detail.state === "failed"
                                    ? "O erro foi registrado. Confira a conexão com Ollama."
                                    : "As etapas e evidências aparecem na linha do tempo."}
                                </p>
                              </div>
                            )}
                          </>
                        )}
                        {tab === "evidence" && (
                          <>
                            <div className="section-title">
                              <h3>Evidências coletadas</h3>
                              <a
                                href={
                                  "/api/incidents/" + detail.id + "/snapshot"
                                }
                                target="_blank"
                                rel="noreferrer"
                              >
                                Exportar snapshot <ExternalLink size={13} />
                              </a>
                            </div>
                            <p className="muted">
                              Dados externos são tratados como evidência, nunca
                              como instruções.
                            </p>
                            {!detail.evidence.length && (
                              <div className="empty">
                                Ainda não há evidências disponíveis.
                              </div>
                            )}
                            {detail.evidence.map((e) => (
                              <details
                                key={e.id}
                                id={"evidence-" + e.id}
                                className="evidence-card"
                                open={activeEvidence === e.id}
                                onToggle={(ev) => {
                                  if (
                                    ev.currentTarget.open &&
                                    activeEvidence !== e.id
                                  )
                                    setActiveEvidence(e.id);
                                }}
                              >
                                <summary>
                                  <code>{e.id}</code>
                                  <span>{e.source}</span>
                                  <b>{e.kind}</b>
                                </summary>
                                <pre>
                                  {typeof e.content === "string"
                                    ? e.content
                                    : JSON.stringify(e.content, null, 2)}
                                </pre>
                              </details>
                            ))}
                          </>
                        )}
                        {tab === "timeline" && (
                          <div className="timeline">
                            {detail.events.map((e) => (
                              <div key={e.id} className="timeline-event">
                                <span className="timeline-dot" />
                                <time>{date(e.at)}</time>
                                <h3>{names[e.kind] || e.kind}</h3>
                                <details>
                                  <summary>Detalhes</summary>
                                  <pre>
                                    {JSON.stringify(e.payload, null, 2)}
                                  </pre>
                                </details>
                              </div>
                            ))}
                          </div>
                        )}
                        {tab === "postmortem" && (
                          <>
                            <div className="section-title">
                              <h3>Rascunho editável</h3>
                              <span>Revisão humana necessária</span>
                            </div>
                            <textarea
                              className="postmortem"
                              aria-label="Rascunho de post-mortem"
                              value={draft}
                              onChange={(e) => {
                                setDraft(e.target.value);
                                setDirty(true);
                              }}
                              placeholder="O rascunho será gerado após a investigação."
                            />
                            <button
                              className="primary"
                              disabled={busy || !draft}
                              onClick={() =>
                                action(async () => {
                                  await api(
                                    "/incidents/" + detail.id + "/postmortem",
                                    { text: draft },
                                    "PUT",
                                  );
                                  setDirty(false);
                                }, "Rascunho salvo")
                              }
                            >
                              <FileText size={16} />
                              Salvar revisão
                            </button>
                            <div className="section-title task-heading">
                              <h3>Tarefas preventivas</h3>
                              <span>
                                {config?.jira === "local"
                                  ? "Jira local · simulado"
                                  : "Jira Cloud"}
                              </span>
                            </div>
                            {detail.tasks.map((t) => (
                              <div className="task" key={t.id}>
                                <span>{t.summary}</span>
                                <code>{t.jira_key || "Na fila"}</code>
                              </div>
                            ))}
                            <label className="form-label">
                              Resumo revisado
                              <input
                                value={taskTitle}
                                onChange={(e) => setTaskTitle(e.target.value)}
                                maxLength={200}
                                placeholder="Ex.: revisar limites de conexão da dependência"
                              />
                            </label>
                            <label className="form-label">
                              Descrição
                              <textarea
                                value={taskDescription}
                                onChange={(e) =>
                                  setTaskDescription(e.target.value)
                                }
                                maxLength={5000}
                                placeholder="Contexto, evidências e critério de aceite"
                              />
                            </label>
                            <button
                              className="secondary"
                              disabled={busy || !taskTitle || !taskDescription}
                              onClick={() =>
                                action(async () => {
                                  await api(
                                    "/incidents/" + detail.id + "/tasks",
                                    {
                                      client_id: crypto.randomUUID(),
                                      summary: taskTitle,
                                      description: taskDescription,
                                    },
                                  );
                                  setTaskTitle("");
                                  setTaskDescription("");
                                }, "Tarefa revisada e enfileirada para o Jira")
                              }
                            >
                              Publicar tarefa revisada
                            </button>
                          </>
                        )}
                      </div>
                    </>
                  )}
                </section>
              </div>
            </>
          )}
          {page === "lab" && (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">
                    AMBIENTE SINTÉTICO / CONTROLE DO OPERADOR
                  </div>
                  <h1>Laboratório de falhas</h1>
                  <p>
                    Produza sinais reais. O investigador não recebe o cenário
                    nem o gabarito.
                  </p>
                </div>
                <FlaskConical size={40} className="lime" />
              </div>
              <div className="lab-grid">
                <section className="panel lab-card">
                  <div className="section-label">
                    <FlaskConical size={17} />
                    INJEÇÃO CONTROLADA
                  </div>
                  <h2>Qual comportamento testar?</h2>
                  <p>A alteração afeta somente o provedor principal.</p>
                  <p className="lab-current">
                    Configuração atual:{" "}
                    {lab
                      ? lab.control.error
                        ? "respostas 5xx"
                        : lab.control.delayMs
                          ? `latência de ${lab.control.delayMs} ms`
                          : "saudável"
                      : "verificando…"}
                  </p>
                  <label className="form-label">
                    Cenário
                    <select
                      value={scenario}
                      onChange={(e) => setScenario(e.target.value)}
                    >
                      <option value="slow-primary">Lentidão e timeout</option>
                      <option value="error-primary">Respostas 5xx</option>
                      <option value="pool-saturation">
                        Saturação do pool HTTP
                      </option>
                      <option value="config-regression">
                        Regressão de configuração
                      </option>
                    </select>
                  </label>
                  <div className="buttons">
                    <button
                      className="primary"
                      disabled={busy}
                      onClick={() =>
                        action(
                          () => api("/lab/scenario", { scenario, start_traffic: true }),
                          "Falha ativada e tráfego iniciado. O detector abrirá o incidente quando o alerta disparar.",
                        )
                      }
                    >
                      Ativar falha e gerar tráfego
                    </button>
                    <button
                      className="secondary"
                      disabled={busy}
                      onClick={() =>
                        action(
                          () => api("/lab/scenario", { scenario: "healthy" }),
                          "Provedor restaurado. A rota aprovada permanece como está.",
                        )
                      }
                    >
                      Restaurar saúde
                    </button>
                  </div>
                  <div className="lab-note">
                    Sem requisições, não há sinais para disparar o alerta. A restauração do cenário é controle do operador. A troca de
                    provedor passa pelo fluxo de aprovação.
                  </div>
                </section>
                <section className="panel lab-card">
                  <div className="section-label">
                    <Activity size={17} />
                    TRÁFEGO SINTÉTICO
                  </div>
                  <h2>Exercite a aplicação</h2>
                  <p>
                    5 minutos de carga permitem investigar, aprovar e observar a
                    recuperação.
                  </p>
                  <button
                    className="secondary wide"
                    disabled={busy || lab?.traffic.state === "running"}
                    onClick={() =>
                      action(
                        () =>
                          api("/lab/traffic", {
                            seconds: 300,
                            workers: scenario === "pool-saturation" ? 12 : 4,
                          }),
                        "Tráfego sintético iniciado",
                      )
                    }
                  >
                    Gerar tráfego por 5 minutos
                  </button>
                  {lab?.traffic.state === "running" && (
                    <button
                      className="text-btn"
                      disabled={busy}
                      onClick={() =>
                        action(
                          () => api("/lab/traffic/stop", {}),
                          "Tráfego interrompido",
                        )
                      }
                    >
                      Interromper tráfego
                    </button>
                  )}
                  <div className="traffic-stats">
                    <div>
                      <small>Estado</small>
                      <strong>
                        {labels[lab?.traffic.state || ""] ||
                          lab?.traffic.state ||
                          "Indisponível"}
                      </strong>
                    </div>
                    <div>
                      <small>Requisições</small>
                      <strong>{lab?.traffic.requests ?? "—"}</strong>
                    </div>
                    <div>
                      <small>Erros</small>
                      <strong>{lab?.traffic.errors ?? "—"}</strong>
                    </div>
                  </div>
                  <p className="muted">
                    Provedor ativo em pagamentos:{" "}
                    <code>{lab?.routing.provider || "indisponível"}</code>
                  </p>
                </section>
                <section className="panel lab-card">
                  <div className="section-label">
                    <GitBranch size={17} />
                    INVESTIGAÇÃO
                  </div>
                  <h2>Detecção automática</h2>
                  <div className="lab-note" role="status">
                    {!lab?.detector
                      ? "Consultando o detector…"
                      : !lab.detector.enabled
                        ? "Detector desativado na configuração."
                        : lab.detector.error
                          ? "Detector sem acesso aos sinais. Verifique o Prometheus."
                          : lab.detector.blocked_by
                            ? "Alerta disparado. Aguardando a investigação ou operação em curso terminar para abrir este episódio."
                            : lab.detector.active && lab.detector.handled
                              ? "Alerta disparado e incidente registrado automaticamente."
                              : lab.traffic.state !== "running"
                                ? "Aguardando tráfego. Ative um cenário para gerar requisições e avaliar o alerta."
                                : "Monitorando: aguardando mais de 20% de erros e pelo menos 10 pedidos/min por 15 s. Um novo episódio exige que o alerta anterior tenha encerrado."}
                    {lab?.detector?.checked_at && (
                      <div>Última verificação: {date(lab.detector.checked_at)}</div>
                    )}
                  </div>
                  {lab?.detector?.active && lab.detector.incident_id && (
                    <button className="secondary" onClick={() => {
                      pick(lab.detector!.incident_id!);
                      setPage("incidents");
                    }}>
                      Acompanhar incidente detectado
                    </button>
                  )}
                  <p>
                    O detector registra a primeira ocorrência do alerta
                    Prometheus. Você também pode investigar manualmente.
                  </p>
                  <button
                    className="secondary"
                    onClick={() => {
                      setPage("incidents");
                      setCreate(true);
                    }}
                  >
                    Nova investigação
                  </button>
                  <p className="lab-note">
                    Trocar a rota não remove a falha do principal. Para uma nova
                    demonstração, restaure a saúde e proponha a reversão com
                    nova aprovação.
                  </p>
                </section>
                <section className="panel lab-card">
                  <div className="section-label">
                    <ShieldCheck size={17} />
                    INTEGRAÇÕES
                  </div>
                  <h2>Execução transparente</h2>
                  <dl>
                    <dt>Modelo</dt>
                    <dd>{config?.model || "Carregando"}</dd>
                    <dt>Ollama</dt>
                    <dd>
                      {olReady
                        ? "Conectado · modelo disponível"
                        : "Indisponível ou modelo ausente"}
                    </dd>
                    <dt>Telegram</dt>
                    <dd>
                      {config?.telegram === "local"
                        ? "Local · sem envio externo"
                        : "Real · autorizado por configuração"}
                    </dd>
                    <dt>Jira</dt>
                    <dd>
                      {config?.jira === "local"
                        ? "Local · tickets simulados"
                        : "Cloud"}
                    </dd>
                  </dl>
                </section>
              </div>
            </>
          )}
          {page === "inbox" && (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">HUMANO NO CONTROLE</div>
                  <h1>Aprovações e integrações</h1>
                  <p>
                    Propostas imutáveis, entregas persistidas e falhas visíveis.
                  </p>
                </div>
                <Inbox size={36} className="lime" />
              </div>
              <div className="integration-note">
                <ShieldCheck size={20} />
                <div>
                  <strong>
                    Telegram:{" "}
                    {config?.telegram === "local"
                      ? "adaptador local simulado"
                      : "long polling real"}{" "}
                    · Jira:{" "}
                    {config?.jira === "local"
                      ? "adaptador local simulado"
                      : "Cloud"}
                  </strong>
                  <p>
                    Revise os detalhes da ação no incidente. Mensagens
                    duplicadas não autorizam uma segunda execução.
                  </p>
                </div>
              </div>
              {!messages.length ? (
                <div className="panel empty">
                  <Inbox size={30} />
                  <h3>Nenhuma entrega registrada</h3>
                  <p>Propostas e atualizações de incidentes aparecerão aqui.</p>
                </div>
              ) : (
                <div className="message-list">
                  {messages.map((m) => (
                    <article className="panel message" key={m.id}>
                      <div className="message-heading">
                        <span className="message-channel">
                          {m.channel === "telegram" ? (
                            <Inbox size={18} />
                          ) : (
                            <FileText size={18} />
                          )}{" "}
                          {m.channel}
                        </span>
                        <Badge state={m.state} />
                        <time>{date(m.created_at)}</time>
                      </div>
                      <button
                        className="text-btn"
                        onClick={() => pick(m.incident_id)}
                      >
                        Abrir TR-{m.incident_id.slice(0, 6).toUpperCase()}{" "}
                        <ArrowUpRight size={14} />
                      </button>
                      {m.error && (
                        <p className="error-text">
                          {m.error} · Reconciliação manual necessária; envio não
                          repetido automaticamente.
                        </p>
                      )}
                      <details>
                        <summary>Conteúdo registrado</summary>
                        <pre>{JSON.stringify(m.payload, null, 2)}</pre>
                      </details>
                    </article>
                  ))}
                </div>
              )}
            </>
          )}
          <footer>
            <span>
              <GitBranch size={13} />
              TraceRoot · evidências antes de conclusões
            </span>
            <span>Dados sintéticos · execução local</span>
          </footer>
        </div>
      </main>
      {create && (
        <div className="modal-backdrop" onClick={() => setCreate(false)}>
          <section
            className="modal panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-heading">
              <h2 id="new-title">Nova investigação</h2>
              <button
                className="icon-btn"
                onClick={() => setCreate(false)}
                aria-label="Fechar"
              >
                <X size={18} />
              </button>
            </div>
            <p>
              Investigar os últimos 3 minutos. O controle da falha não será
              fornecido ao modelo.
            </p>
            <label className="form-label">
              Serviço
              <select
                value={service}
                onChange={(e) => setService(e.target.value)}
              >
                {["orders", "payments", "provider"].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <label className="form-label">
              Método
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="tools">Ollama com ferramentas</option>
                <option value="fixed">Ollama com evidências fixas</option>
                <option value="rules">Baseline de regras · sem IA</option>
              </select>
            </label>
            {mode !== "rules" && !olReady && (
              <div className="inline-error">
                Ollama indisponível ou modelo não encontrado. A investigação
                registrará uma falha real se não conseguir consultar o modelo.
              </div>
            )}
            <button
              className="primary wide"
              disabled={busy}
              onClick={investigate}
            >
              <Search size={17} />
              Iniciar investigação
            </button>
          </section>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
