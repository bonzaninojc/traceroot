# ADR 0002 — Ollama, fluxo único e ações aprovadas

Estado: implementado em v0.2; validação registrada em VALIDATION-v2.md.

## IA local

Ollama é o provedor padrão, acessado via `/api/chat`, com `stream:false` e schema
JSON Pydantic no campo `format`. O modelo padrão é `qwen2.5-coder:14b`, porque já
estava instalado neste Mac. O tamanho de aproximadamente 9 GB em Q4_K_M cabe no
orçamento local de 32 GB junto ao laboratório. Não houve download de outro modelo.
No Mac, Ollama nativo usa Metal; o perfil Docker opcional é CPU e será mais lento.
A versão nativa instalada e digest do modelo são registrados na validação; a API
`/api/config` mostra conectividade, presença e digest sem revelar credenciais.

`LLM_MODE=local` é um baseline determinístico explícito, não uma IA simulada que
finge inferência. Falhas Ollama não fazem fallback silencioso. Temperatura zero,
contexto 8192 e saída limitada; orçamento externo de 180 s, 12 consultas, 18.000
caracteres de evidência, 12 logs e 3 traces por busca (configuráveis), até 40 spans normalizados por trace. Sem retries automáticos do
modelo. Falha estrutural/referência inválida é persistida como investigação falha.

Um StateGraph executa coleta, planejamento, ferramentas, comparação e validação.
Logs, runbooks e histórico são dados não confiáveis. O modelo seleciona apenas
nomes tipados e parâmetros validados; não escreve PromQL/LogQL nem recebe shell.
Somente IDs de traces previamente observados podem ser consultados ao vivo.
O grafo não é um sistema com múltiplos agentes.

Pydantic não valida verdade. O schema de geração restringe citações aos IDs coletados. IDs inexistentes e
referências a consultas falhas também são rejeitados no servidor. Traces são
normalizados para reduzir contexto sem omitir serviço, status e duração; os sinais
completos permanecem no Grafana. A classificação de saúde é determinada pelas métricas, não pelo enum
escolhido pelo modelo. Uma inferência real retornou `healthy` mesmo descrevendo
erros altos: a classificação final passou a ser confrontada com regras, guardando
`usage.model_conclusion`, `classification_adjusted` e a origem da classificação.
A avaliação mede separadamente o resultado bruto do modelo e o resultado validado.
Não se apresentam as hipóteses como causas confirmadas ou probabilidades calibradas.
As checagens textuais de afirmação causal são heurísticas, não verificação semântica.

## Estado durável e aprovação

PostgreSQL e Alembic persistem incidentes, evidências, eventos, jobs, propostas,
entregas, deploys e tarefas. O grafo usa estado em memória durante cada execução;
um restart marca investigação interrompida como falha explícita, sem alegar retomada
por checkpoint. A fila e a linha do tempo são duráveis. Um processo Uvicorn/worker
é suportado; não executar múltiplas réplicas sem separar reconciliação e leases.

Propostas têm UUID, conteúdo imutável e hash SHA-256 incluindo alvo, parâmetros,
expiração e observação. Não existe endpoint de edição. Nova proposta invalida
pendentes e exige outro clique. A transação bloqueia o incidente e usa update
condicional da proposta. Callbacks conferem usuário/chat, estado, hash e expiração.
Duplicatas retornam o estado existente. Telegram real usa long polling e offset
persistido; o ID curto do callback aponta para a proposta imutável no banco.

O executor privado recebe só `switch_provider`, `expected`, `target`, `proposal_id`.
Ele mantém recibos duráveis em SQLite próprio e serializa ações. O serviço Java
revalida a rota esperada e aplica uma troca idempotente. Não há shell, montagem de
socket Docker ou código gerado pelo LLM. O endpoint interno Java exige chave de
laboratório; é exposto apenas no ambiente local e não é ferramenta do investigador.

Uma escrita com resposta perdida fica `unknown`; não é repetida automaticamente.
Após sucesso, aguarda-se 75 s e medem-se pedidos na última janela de 60 s, erro e
p95, além da rota e último ID de operação. Tráfego insuficiente ou sinais ausentes
produzem `inconclusive`. Critérios são configuráveis. Reiniciar payments perde a
rota em memória; a checagem do ID/rota torna a observação inconclusiva. Não confundir
recuperação com prova causal. Reversão passa por outra proposta e aprovação.

## Fronteiras e integrações

O backend não recebe mount de controle, cenários ou avaliação. O executor tem o
arquivo de injeção e APIs de laboratório. O roteador HTTP `/api/lab` serve apenas
à área do operador; não é registrado no catálogo de ferramentas LLM. São fronteiras
de capacidade da aplicação, não uma sandbox para executar código arbitrário.

Jira e Telegram usam adaptadores locais por padrão e mostram SIMULADO. Modos reais
exigem credenciais, configuração e `ALLOW_EXTERNAL_WRITES=true` (autorização explícita
pelo operador). Nenhum envio externo faz parte dos testes. Outbox com dedupe impede
reenfileirar o mesmo evento. Envio incerto fica ambíguo para reconciliação; não se
promete exactly-once em APIs externas sem suporte transacional. Jira reconcilia por
label única antes de criar, persiste o mapeamento e atualiza o mesmo ticket. Uma
criação ambígua bloqueia nova criação até reconciliação. Transições são IDs mapeados.

Post-mortem é rascunho editável. Eventos posteriores preservam edições humanas e
registram uma nova sugestão na linha do tempo. Tarefas só são publicadas após revisão
explícita na interface, com chave de idempotência e referência ao incidente original.

## Referências oficiais

- https://docs.ollama.com/api/chat
- https://docs.ollama.com/capabilities/structured-outputs
- https://docs.ollama.com/macos
- https://docs.ollama.com/docker
- https://docs.langchain.com/oss/python/langgraph/graph-api
- https://docs.sqlalchemy.org/en/20/orm/versioning.html
- https://core.telegram.org/bots/api#getupdates
- https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/
- https://docs.spring.io/spring-framework/docs/6.2.x/javadoc-api/org/springframework/http/client/HttpComponentsClientHttpRequestFactory.html
- https://hc.apache.org/httpcomponents-client-5.4.x/5.4.4/httpclient5/apidocs/org/apache/hc/client5/http/impl/io/PoolingHttpClientConnectionManagerBuilder.html
