# TraceRoot

**Agente de IA que investiga incidentes em microsserviços Java, propõe a correção e só age com aprovação humana.**

Um alerta do Prometheus abre o incidente. Um grafo LangGraph com LLM local (Ollama) consulta métricas, logs e traces por ferramentas tipadas, monta hipóteses citando evidências verificáveis e gera uma **proposta imutável** de ação. Depois que uma pessoa aprova, um executor isolado aplica a troca, mede a recuperação e o sistema redige o post-mortem.

![Java](https://img.shields.io/badge/Java%2021-Spring%20Boot-6DB33F?logo=springboot&logoColor=white)
![LangGraph](https://img.shields.io/badge/Agente-LangGraph-1C3C3C)
![Ollama](https://img.shields.io/badge/LLM-Ollama%20%C2%B7%20qwen2.5--coder%2014B-000000)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Observability](https://img.shields.io/badge/Prometheus%20%C2%B7%20Loki%20%C2%B7%20Tempo-Grafana-F46800?logo=grafana&logoColor=white)
![React](https://img.shields.io/badge/UI-React%2019-61DAFB?logo=react&logoColor=black)

<p align="center">
  <img src="docs/media/traceroot-dashboard.jpg" alt="Investigação com hipóteses e evidências" width="48%">
  <img src="docs/media/flow-tracker.jpg" alt="Fluxo do incidente até a recuperação observada" width="48%">
</p>

---

## O ciclo completo

```mermaid
sequenceDiagram
  autonumber
  participant P as Prometheus
  participant G as Agente (LangGraph + Ollama)
  participant H as Operador
  participant E as Executor isolado
  participant S as payments (Spring Boot)
  P->>G: alerta: >20% de erros, ≥10 req/min, por 15 s
  G->>G: consulta métricas, logs (Loki) e traces (Tempo) por ferramentas tipadas
  G->>H: hipóteses + evidências com IDs + proposta imutável (hash, validade, reversão)
  H->>E: aprova a versão exata da proposta (Telegram ou painel)
  E->>S: troca tipada de rota (primary → fallback)
  E->>G: recibo durável da execução
  G->>H: recuperação medida (erro, p95, volume) + post-mortem + tarefa no Jira
```

## O que torna o agente confiável

Construir um agente que "faz coisas" em infraestrutura é fácil. O difícil é fazer um em que dá para confiar. As decisões centrais foram:

- **Sem shell, sem PromQL/LogQL livre.** O modelo só escolhe ferramentas de um catálogo tipado com parâmetros validados. Ele não consegue executar comandos nem consultar o que quiser.
- **Citações restritas por schema.** O schema JSON enviado ao decoder só aceita IDs de evidências realmente coletadas, e o servidor rejeita IDs inexistentes.
- **A métrica manda, não o modelo.** Numa execução real, o LLM descreveu erros altos e classificou o serviço como `healthy`. Desde então, saúde e impacto vêm das regras de métrica, e a opinião bruta do modelo fica guardada para avaliação.
- **Aprovação de verdade.** A proposta tem versão, hash e validade. Dois cliques simultâneos geram uma única execução (lock + update condicional, coberto por teste de concorrência). A reversão exige **outra** aprovação.
- **Isolamento.** O investigador não enxerga os cenários de falha, os gabaritos nem o controle do laboratório. A ação passa por um executor privado com recibos e deduplicação.
- **Sem fallback silencioso.** Se o Ollama falhar, a investigação falha de forma explícita. O modo de regras é um baseline declarado, não uma IA de mentira.

## Resultados (execuções reais, Mac M4)

| Verificação | Resultado |
| --- | --- |
| Investigação **ao vivo** com Ollama | Alerta real → 12 consultas a sinais → relatório validado → ação aprovada → **recuperação observada** e reversão aprovada |
| Replay com ferramentas | 2 chamadas ao modelo, 4 consultas, referências 100% válidas |
| Concorrência na aprovação | 2 cliques simultâneos → **1 aprovação, 1 execução** |
| Testes | 7 JUnit (Java 21) + 18 pytest + `promtool test rules` + integração ponta a ponta |
| Custo por investigação | ~9k tokens de entrada / ~700 de saída, US$ 0 (modelo local) |

**Bugs que os testes encontraram** (e que viraram regra): o LLM colocou descrições de log em campos de ID, a duplicata de clique retornava 409, o limite de payload não contava escapes JSON e uma única requisição com erro disparava inferência. Detalhes em [`docs/VALIDATION-v2.md`](docs/VALIDATION-v2.md).

## Arquitetura

```mermaid
flowchart LR
  UI[Painel React] --> API[FastAPI + worker]
  API --> DB[(PostgreSQL)]
  API --> AI[Ollama local]
  API --> INT[Jira / Telegram]
  API -->|ferramentas de leitura| SIG[Prometheus / Loki / Tempo]
  API -->|ação aprovada| EX[Executor privado]
  EX -->|troca tipada| PAY[payments]
  TR[Tráfego sintético] --> ORD[orders] --> PAY --> PROV[provider]
  ORD & PAY & PROV -->|OTel · Micrometer · logs JSON| ALLOY[Alloy] --> SIG
```

| Pasta | Conteúdo |
| --- | --- |
| `services/java` | Microsserviços Spring Boot (Java 21, Maven): `orders → payments → provider`, pool HTTP real e roteamento com pré-condição |
| `backend` | FastAPI, grafo LangGraph, ferramentas tipadas, aprovação, observação de recuperação, outbox e migrações Alembic |
| `executor` | Injeção de falhas, tráfego e ação tipada com recibos duráveis |
| `evaluation` | Snapshots dev/test separados e scorer fora do backend (o agente nunca vê o gabarito) |
| `infra` | Prometheus, Loki, Tempo, Alloy e Grafana provisionados |
| `showcase` | Página de apresentação interativa (estática, sem dependências) |
| `docs` | [ADRs](docs/adr/), [plano](docs/PLAN.md), [validação](docs/VALIDATION-v2.md) e [integrações reais](docs/INTEGRATIONS.md) |

**Cenários de falha simulados:** provedor lento (timeout), respostas 5xx, saturação do pool HTTP e regressão de configuração.

## Rodar

Requisitos: Docker Compose v2, Make, Python 3.10+ e Ollama.

```sh
cp .env.example .env
ollama pull qwen2.5-coder:14b
make up
```

- Painel: http://127.0.0.1:5180 (abra **Laboratório** → "Respostas 5xx" → **Ativar falha e gerar tráfego**)
- Grafana: http://127.0.0.1:3300

```sh
make test-backend        # contratos, concorrência, expiração
make test-integration    # regras + ação real + recuperação + reversão
make test-ollama-live    # alerta real + Ollama + ações (~4–7 min)
make evaluate            # replay sobre snapshots, sem executar ações
```

O passo a passo completo da demonstração, o diagnóstico e os limites operacionais estão em [`docs/GUIA.md`](docs/GUIA.md).

## Limitações honestas

- É um **laboratório local** com dados sintéticos, sem garantia de produção, com um único worker.
- Uma referência válida não prova suporte semântico. Numa hipótese ao vivo, o modelo confundiu o status do upstream com o do serviço.
- O conjunto de avaliação é pequeno, e a matriz completa LLM × casos de teste ainda não foi executada.
- Jira e Telegram reais estão implementados, mas por padrão rodam com adaptadores locais simulados.

---

<details>
<summary><b>English summary</b></summary>

**TraceRoot** is a human-in-the-loop incident-response agent for Java microservices. A Prometheus alert opens an incident, and a LangGraph workflow backed by a local LLM (Ollama) investigates through a typed tool catalog over Prometheus, Loki and Tempo (no shell, no free-form queries). It produces hypotheses whose citations are schema-restricted to collected evidence IDs, plus an immutable, versioned remediation proposal. After explicit approval, a private executor applies a typed route switch to a Spring Boot service, measures recovery (error rate, p95, volume) and drafts a post-mortem and a Jira task. Health classification comes from metric rules rather than the model's opinion. Validated end to end on real alerts, with concurrency-safe approvals and separate approval for rollback.
</details>

**Autor:** Julio Cesar Bonzanino
