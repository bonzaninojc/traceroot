# Plano incremental

O produto completo é o objetivo do repositório. Esta entrega cobre somente M1.
Cada marco exige execução e evidências antes de avançar. Não há agentes paralelos.

1. **M1 — laboratório e investigação manual:** Java 21, pedidos/pagamentos/provedor,
   operação saudável, lentidão e 5xx, restauração, tráfego sintético, sinais via Alloy,
   dashboard e teste integrado verificando correlação. Critério: demonstrar sintomas
   e localizar a dependência sem consultar o controle da falha.
2. **M2 — investigação sobre snapshots:** FastAPI, Pydantic, PostgreSQL, migrações,
   histórico, identificadores de evidência, relatório e adaptador LLM local explícito.
   Primeiro regras e LLM com evidências fixas; depois LangGraph único, ferramentas
   tipadas com consultas predefinidas, limites e validação de referências.
3. **M3 — aprovação e ação:** catálogo de troca de provedor, proposta imutável,
   expiração, autorização de usuário/chat, persistência e trava transacional,
   idempotência e observação de recuperação. Telegram local antes de long polling real.
4. **M4 — incidentes e memória:** Jira local antes de Cloud configurável, outbox e
   mapeamento único, eventos de deploy, busca textual/metadados, post-mortem editável,
   publicação explícita de tarefas preventivas.
5. **M5 — experiência e avaliação:** React/TypeScript/Vite, laboratório separado,
   evidências/hipóteses/contradições, replay e avaliação ativa com splits separados,
   métricas determinísticas, tokens/custo configurável; saturação de pool e regressão
   de configuração; demonstração final de 3–5 minutos.

Não antecipar Kubernetes, Kafka, embeddings, treinamento ou múltiplos agentes.
Versões de Python, frontend e PostgreSQL serão verificadas antes do marco respectivo.

## Atualização v0.2 — integração solicitada

Ollama substitui a hipótese inicial de um provedor externo por API como padrão.
Foram implementadas as verticais M2–M5: investigação ao vivo/replay, PostgreSQL,
propostas e executor, adaptadores locais e reais configuráveis, post-mortem/tarefas,
painel React e avaliação determinística. Pool HTTP e regressão de configuração
foram adicionados ao laboratório. O registro de testes distingue cada funcionalidade
executada de integrações externas que permanecem sem credenciais.

Limites conscientemente mantidos: um único processo de worker, sem retomada de nó
do grafo após restart, adaptadores reais sem validação contra contas externas,
avaliação pequena e mecanismos de suporte semântico heurísticos. Esses limites não
são apresentados como robustez de produção. Veja ADR 0002 e VALIDATION-v2.md.

## Acompanhamento visual do fluxo

O painel passa a mostrar registro, investigação, aprovação, execução, verificação
e geração do rascunho, incluindo os cinco nós do grafo e o resultado de cada ciclo.
A projeção usa eventos persistidos e a proposta mais recente; não estima porcentagem
de progresso. Entregas das integrações e indisponibilidade de atualização são
mostradas separadamente. A implantação desta alteração atualiza apenas o frontend.
