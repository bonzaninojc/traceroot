# TraceRoot

Investigação e resposta a incidentes em microsserviços Java, com **Ollama local**,
evidências verificáveis e aprovação humana antes de qualquer ação.

O fluxo integrado gera tráfego sintético, detecta degradação por regra Prometheus,
investiga com um único LangGraph, persiste evidências no PostgreSQL, cria uma
proposta imutável, aguarda aprovação, troca o provedor no laboratório e mede a
recuperação. Inclui painel React, post-mortem editável, tarefas preventivas e replay.
**Jira e Telegram usam adaptadores locais simulados por padrão.** Os adaptadores
reais estão implementados e exigem credenciais e autorização explícita por ambiente.

## Iniciar no Mac

Requisitos: Docker com Compose v2+, Python 3.10+, Make e Ollama. O build Java 21 e
Python 3.12 ocorre em containers. Imagens ARM64 verificadas. Reserve aproximadamente
6 GB para a stack, mais memória para o modelo (o 14B Q4 instalado ocupa cerca de
9 GB em disco). O primeiro build usa internet para baixar imagens e dependências.

```sh
cp .env.example .env
# Em outro terminal, se o Ollama ainda não estiver rodando:
ollama serve
# Consulte ollama list; para instalar o modelo padrão, se necessário:
ollama pull qwen2.5-coder:14b
make up
```

O modelo já estava instalado no ambiente de desenvolvimento; não houve novo
download durante a integração. Ollama nativo usa a GPU Apple Silicon. Configure
outro modelo instalado em `OLLAMA_MODEL` se desejar e avalie sua adequação.
Sem modelo, escolha explicitamente `LLM_MODE=local`: o painel e os relatórios
identificam o baseline de regras. Falha Ollama não muda silenciosamente de modo.

- **[Painel TraceRoot](http://127.0.0.1:5180)** — interface principal.
- [Grafana](http://127.0.0.1:3300/d/traceroot-lab) — `admin` / `traceroot-local`.
- [API e contratos](http://127.0.0.1:18000/docs).
- [Prometheus e alertas](http://127.0.0.1:9090/alerts).

Use **127.0.0.1**, pois localhost pode resolver para IPv6 e atingir outro processo
do host. Portas são publicadas apenas em loopback. As chaves padrão são para uso
local; se alterar `TRACEROOT_API_KEY`, configure a mesma chave no botão do cabeçalho.
A senha inicial do Grafana é aplicada somente na criação de seu volume.

## Demonstrar o ciclo completo

1. Abra **Laboratório**, mantenha a rota `primary`, selecione “Respostas 5xx” e clique em
   **Ativar falha e gerar tráfego** (5 minutos de carga). O painel separa injeção de falha das evidências do agente.
2. Com ao menos 10 pedidos por minuto, mais de 20% de erros e período de 15 s,
   o detector cria um incidente.
   Também é possível iniciar investigação manual de últimos 3 minutos, escolhendo
   regras, Ollama com evidências fixas ou Ollama com ferramentas.
3. Revise evidências, hipóteses, contradições e dados ausentes. Abra os IDs de
   evidência; exporte snapshot para replay se desejar.
4. No adaptador Telegram local, clique **Aprovar e executar** na proposta exata.
   Versão/hash, validade, parâmetros, efeito esperado e reversão são apresentados.
   No modo Telegram real, esse clique acontece no chat autorizado.
5. Mantenha tráfego ativo durante a observação de 75 s. O backend revalida a
   degradação antes da ação e mede erro, p95, volume e rota após a troca. Sem dados,
   o resultado é inconclusivo. Recuperação não prova causa raiz.
6. Revise o post-mortem e publique uma tarefa preventiva no **Jira local simulado**.
   A caixa de integrações registra entregas e falhas sem depender de contas externas.
7. Restaure a saúde do principal na área do laboratório. Use **Propor reversão** e
   uma **nova aprovação** para retornar à rota original; mantenha tráfego ativo.

A investigação pode levar dezenas de segundos ou minutos, conforme modelo e
hardware. Não execute testes/cenários ativos simultaneamente. Um incidente novo
é aberto por borda de alerta; mantenha tráfego saudável até o alerta limpar antes
de repetir a demonstração. `make down` encerra a stack e preserva os volumes.

## Verificação

```sh
make test-backend       # contratos, referências, concorrência, expiração, recuperação
make test-executor      # recibos, parâmetros vinculados e deduplicação
make test               # observabilidade e falhas originais M1; requer rota primary
make test-integration   # regras + ação real local + recuperação + reversão (~3 min)
make test-ollama        # inferência REAL em snapshots fixos e com ferramentas
make test-ollama-live   # alerta real + Ollama/ferramentas ao vivo + ações (~4–7 min)
make evaluate          # comparação sobre snapshots dev; não executa ações
```

Testes ativos exigem Jira/Telegram locais, envios externos desligados, rota primary
e nenhuma carga já rodando. O teste Ollama ao vivo exige detector habilitado e
alerta anterior limpo. O teste M1 e testes integrados injetam falhas e sempre
restauram o arquivo de controle em `finally`. Um encerramento forçado pode exigir
`make restore`; a rota aprovada é revertida por outra proposta, sem atalho oculto.
`make up` prepara a falha saudável, mas não reinicia a rota de um payments já ativo.

Resultados realmente executados: [M1](VALIDATION.md) e
[v0.2 integrada](VALIDATION-v2.md). Artefatos locais de teste ficam em `.runtime/`,
ignorados pelo Git. Replays sintéticos não são medições de produção nem substituem
avaliação ativa. [Detalhes da avaliação](../evaluation/README.md).

## Arquitetura

```mermaid
flowchart LR
  UI[Operador / React] --> API[FastAPI e worker]
  API --> DB[(PostgreSQL)]
  API --> AI[Ollama local]
  API --> Integracoes[Jira / Telegram]
  API -->|ferramentas de leitura| Sinais[Prometheus / Loki / Tempo]
  API -->|ação aprovada| Executor[Executor privado]
  Executor -->|troca tipada| Pagamentos[payments]
  Executor -->|controle privado| Provedor[provider]
  Trafego[Tráfego sintético] --> Pedidos[orders]
  Pedidos --> Pagamentos --> Provedor
  Pedidos & Pagamentos & Provedor --> Alloy
  Alloy --> Sinais
```

O caminho HTTP é `orders → payments → provider`. O diagrama separa o acesso do
executor ao controle da aplicação dos sinais que o investigador pode consultar.
Não há mount de cenários, controle ou gabaritos na imagem do backend. Nenhuma
ferramenta permite shell, código arbitrário, PromQL ou LogQL livres. O roteador
`/api/lab` é para o operador e não faz parte do catálogo LLM.

- `services/java`: Spring Boot/Maven, pool HTTP real de duas conexões, roteamento
  com pré-condição e chave interna; sem retries automáticos de pagamento.
- `backend`: FastAPI, grafo explícito, consultas tipadas, histórico, aprovação,
  observação, outbox, adaptadores e migrações Alembic.
- `executor`: injeção privada, tráfego e ação tipada com recibos duráveis próprios.
- `frontend`: React/TypeScript/Vite, nginx com proxy para API; sem fontes/CDNs.
- `infra`: métricas/logs/traces e Grafana provisionados.
- `scenarios`: CLI privado original e geração de tráfego.
- `evaluation`: snapshots separados dev/test e scorer fora do backend.
- `runbooks`: procedimentos versionados, sem gabarito de injeção.
- `docs`: [briefing](BRIEF.md), [plano](PLAN.md),
  [ADR M1](adr/0001-local-lab.md), [ADR integrada](adr/0002-ollama-and-approved-actions.md),
  [integrações reais](INTEGRATIONS.md) e [demonstração](DEMO.md).

## Observabilidade e cenários

Micrometer → Alloy scrape → Prometheus (HTTP/JVM e pool). Logs JSON em volume →
Alloy → Loki. OTel Java Agent → Alloy OTLP → Tempo. Exportadores OTel de métricas e
logs estão desligados para evitar duplicidade. JSON inclui serviço, horário, nível,
trace_id/span_id nas requisições. Não há acesso ao socket Docker pelo coletor.
Retenção dos armazenamentos: 48 h; logs locais rotacionados. Sampling de traces 100%
apenas para este laboratório. Dashboard e fontes são provisionados no Grafana.

Cenários: saudável; principal lento (1500 ms > timeout 800 ms); 503 no principal;
pressão no pool HTTP (2 conexões, lease de 100 ms, provedor com 650 ms e carga alta);
regressão de configuração (1100 ms, evento de alteração público sem revelar gabarito).
O alternativo permanece saudável. Erro do pagamento chega como 502 no pedido:
um timeout no pagamento pode ser 504, mas o pedido recebeu uma resposta HTTP de erro.

Para investigação manual, use `{service="payments"} | json` em Loki e abra trace_id
no Tempo. Veja o [runbook](../runbooks/payments-dependency.md). Também é possível usar
`make scenario` ou `python3 scenarios/lab.py run --scenario pool-saturation --workers 12`.
A área Lab integra o registro de alteração para config-regression; o CLI original
só manipula injeção e tráfego e não registra deploys na API.

## Limites operacionais

É um laboratório local com dados sintéticos, sem garantia de produção. Apenas um
processo Uvicorn/worker é suportado. Jobs são duráveis, mas um restart interrompe a
investigação atual e exige reexecução explícita; não há retomada por nó LangGraph.
Escritas de resultado incerto não são repetidas; ficam para revisão/reconciliação.
Reiniciar payments perde a rota em memória, e a observação detecta divergência do
último ID de operação. Ações não são shell e ficam limitadas ao laboratório.

Referências válidas não provam suporte semântico. A saúde observada segue regras
métricas; o enum bruto do modelo é preservado em usage para avaliar discordâncias.
Não há confirmação automática de causa interna, probabilidades calibradas ou
avaliador LLM obrigatório. O conjunto de avaliação ainda é pequeno e sintético.

Telegram/Jira reais, imagem Ollama CPU e AMD64 não foram validados contra serviços
externos neste ambiente. Workflows Jira com campos obrigatórios extras precisam de
extensão do adaptador. Leia as limitações e condições reais em
[INTEGRATIONS](INTEGRATIONS.md). Não há Kubernetes, Kafka, embeddings, treino,
fine-tuning ou múltiplos agentes.

## Diagnóstico

`docker compose ps`, `make logs` e `/api/config` mostram a situação real. Um erro de
modelo ausente exige ajustar `OLLAMA_MODEL` ou instalar o modelo. Verifique o acesso
a `host.docker.internal` no seu runtime Docker. Não exponha Ollama publicamente.
Para TypeScript local: `npm ci && npm run dev` dentro de frontend. Após alterações,
`docker compose up -d --build`. Use a chave da API em mutações; configurações estão
em `.env.example`. Não apague volumes ou recibos para contornar aprovações.
