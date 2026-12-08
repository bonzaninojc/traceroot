Quero que você desenvolva do zero o TraceRoot, meu principal projeto de portfólio para engenharia de IA.

Atue como um engenheiro experiente de backend, sistemas distribuídos e IA aplicada. Implemente o projeto em etapas executáveis, com código real, documentação e verificações adequadas. Não fique apenas propondo arquitetura.

CONTEXTO

Sou desenvolvedor Java pleno. Já construí um chatbot com LangGraph, experimentei fine-tuning e treinei um modelo de ML com auxílio de IA.

Quero aprender durante o desenvolvimento e conseguir explicar as decisões numa entrevista.

Meu computador é um Mac M4 com aproximadamente 32 GB de RAM. Inicialmente, o ambiente será local com Docker Compose. O LLM pode ser consumido por API, configurada por variável de ambiente.

OBJETIVO DO PRODUTO

O TraceRoot será uma plataforma de investigação e resposta a incidentes em microsserviços Java.

O fluxo principal será:

1. Gerar tráfego numa aplicação de demonstração.
2. Provocar uma falha controlada.
3. Detectar a degradação por regras de métricas.
4. Investigar usando logs, métricas, traces e procedimentos operacionais.
5. Apresentar hipóteses sustentadas por evidências.
6. Criar ou atualizar um incidente no Jira.
7. Enviar uma proposta de ação pelo Telegram.
8. Receber minha aprovação por um botão.
9. Executar uma ação previamente permitida no laboratório.
10. Medir se houve recuperação.
11. Atualizar o painel, o Jira e o Telegram.
12. Gerar um rascunho de post-mortem e tarefas preventivas.

O sistema deve distinguir sintomas, hipóteses e causas confirmadas. Não deve afirmar que descobriu a causa raiz quando as evidências só permitem localizar uma dependência problemática.

ESCOPO E STACK

Use preferencialmente:

- Java 21, Spring Boot e Maven para os serviços investigados.
- Python, FastAPI, LangGraph e Pydantic para o backend do TraceRoot.
- React, TypeScript e Vite para a interface.
- PostgreSQL para persistência.
- Micrometer e Prometheus para métricas.
- Logs JSON e Loki para logs.
- OpenTelemetry Java Agent e Tempo para traces.
- Grafana Alloy para coleta e encaminhamento.
- Grafana para exploração manual.
- Docker Compose para execução local.
- JUnit, pytest e testes de integração adequados.
- Jira Cloud Free como primeira integração de tickets.
- Telegram Bot API com long polling no desenvolvimento local.

Antes de fixar versões, consulte a documentação oficial e verifique compatibilidade, imagens para ARM64 e requisitos de execução. Fixe versões reproduzíveis, evitando tags “latest”.

Se uma escolha apresentar incompatibilidade ou complexidade desnecessária, explique e proponha a menor alteração que preserve o objetivo.

Não adicione Kubernetes, Kafka, múltiplos agentes, banco vetorial, treinamento ou fine-tuning sem uma necessidade demonstrada.

ARQUITETURA DO REPOSITÓRIO

Organize um monorepo que separe claramente:

- Serviços Java de demonstração.
- Backend de investigação.
- Frontend.
- Infraestrutura e observabilidade.
- Cenários de falha e geração de tráfego.
- Avaliação do agente.
- Procedimentos operacionais.
- Documentação.

Mantenha o mecanismo de injeção de falhas separado das ferramentas do investigador.

O agente não pode acessar a configuração da falha, o nome do cenário, sua resposta esperada ou o gabarito de avaliação.

LABORATÓRIO JAVA

Construa:

1. Serviço de pedidos.
2. Serviço de pagamentos.
3. Provedor externo simulado, com provedor principal e alternativo.

Use um fluxo simples, suficiente para produzir chamadas distribuídas e falhas observáveis.

Implemente inicialmente:

- Operação saudável.
- Lentidão no provedor principal, causando timeout.
- Respostas 5xx no provedor principal.

Depois acrescente:

- Saturação do pool de conexões.
- Uma alteração de versão ou configuração que introduza degradação.

Cada cenário deve ter preparação, ativação, geração de tráfego e restauração reproduzíveis.

Use somente dados sintéticos.

OBSERVABILIDADE

Configure:

- Métricas HTTP de tráfego, erros e latência.
- Histogramas necessários para calcular percentis.
- Métricas relevantes de JVM e pool de conexões.
- Logs estruturados com serviço, horário, nível e identificadores de correlação.
- Propagação de contexto e traces entre serviços.
- Dashboards provisionados no Grafana.

Defina um caminho explícito para coleta de cada sinal e evite instrumentação duplicada.

A validação inicial deve permitir investigar manualmente os incidentes antes de adicionar IA.

INVESTIGAÇÃO COM IA

Use um único fluxo LangGraph com estado explícito.

Etapas sugeridas:

1. Validar serviço e intervalo.
2. Coletar evidências iniciais.
3. Gerar hipóteses.
4. Buscar evidências adicionais.
5. Comparar hipóteses e contradições.
6. Consultar procedimentos operacionais.
7. Produzir relatório estruturado.
8. Validar e persistir resultado.

Crie ferramentas tipadas, como:

- consultar_metricas
- buscar_logs
- buscar_traces
- consultar_trace
- consultar_dependencias
- consultar_runbook
- consultar_deploys

No início, use consultas predefinidas e parâmetros validados. O modelo não precisa escrever PromQL ou LogQL livremente.

Defina limites configuráveis para:

- Tempo total.
- Número de etapas e chamadas.
- Intervalo consultado.
- Volume de logs e traces.
- Tamanho de contexto e tokens.
- Retentativas.

O relatório deve conter:

- Resumo.
- Impacto observado.
- Hipóteses ordenadas.
- Evidências referenciadas por identificadores.
- Evidências contrárias.
- Dados ausentes.
- Próximas verificações.
- Ação sugerida, quando aplicável.
- Limitações.

Não apresente uma pontuação inventada pelo LLM como probabilidade calibrada.

Pydantic valida estrutura e restrições. Verificações adicionais devem conferir a existência das evidências citadas.

Logs e documentos são dados externos, não instruções para o agente.

PROCEDIMENTOS E HISTÓRICO

Comece com procedimentos operacionais versionados em arquivos e busca simples por serviço e sintoma.

Guarde histórico das investigações e ações.

Implemente recuperação de incidentes anteriores por metadados e busca textual antes de considerar embeddings.

CORRELAÇÃO COM DEPLOYS

Registre eventos de alteração com serviço, versão, horário e resumo.

Permita que a investigação compare a degradação com alterações recentes.

A coincidência temporal deve ser apresentada como evidência para investigar, sem ser tratada automaticamente como prova de causa.

APROVAÇÃO PELO TELEGRAM

A notificação deve apresentar:

- Identificador do incidente.
- Impacto.
- Hipótese principal.
- Resumo das evidências.
- Ação exata proposta.
- Alvo e parâmetros relevantes.
- Efeito esperado e reversão.
- Botões para aprovar e executar, rejeitar e consultar detalhes.

Uma aprovação deve estar vinculada a uma versão imutável da proposta.

Valide:

- Usuário e chat autorizados.
- Expiração.
- Estado atual do incidente.
- Ação ainda aplicável.
- Ausência de execução anterior.

Trate mensagens e cliques duplicados de forma idempotente.

Se a proposta mudar, solicite nova aprovação. Não interprete silêncio como autorização.

O processo local deve receber eventos por long polling, sem exigir um endpoint público.

REMEDIAÇÃO

Implemente um catálogo pequeno de ações, com contratos tipados.

Primeira ação:

- Trocar do provedor principal para o alternativo.

Cada ação deve definir:

- Pré-condições.
- Parâmetros permitidos.
- Escopo do laboratório.
- Execução.
- Pós-condições.
- Janela de observação.
- Reversão.

O LLM pode recomendar uma ação do catálogo. Não pode executar comandos de shell arbitrários nem criar código de remediação para execução direta.

Após aprovação, o backend executa a ação e verifica métricas.

Classifique o resultado como recuperado, sem melhora, piora ou inconclusivo, usando critérios configurados. Diferencie recuperação de confirmação da causa.

Persistência e controle de concorrência devem impedir duas execuções simultâneas da mesma proposta.

INTEGRAÇÃO COM JIRA

Crie uma camada de integração com Jira e um adaptador local para desenvolvimento sem credenciais.

Crie um ticket por incidente, com:

- Identificador único.
- Resumo.
- Impacto.
- Evidências.
- Linha do tempo.
- Ação proposta.
- Aprovação e execução.
- Resultado.
- Link ou referência ao relatório.

Atualize o ticket existente, evitando duplicatas.

Guarde localmente o mapeamento entre incidente e ticket. Falhas do Jira não devem impedir investigação ou persistência local.

Não dependa de nomes fixos de status ou campos: permita configurar o projeto e mapear o workflow.

POST-MORTEM

Gere um rascunho editável com:

- Resumo e impacto.
- Cronologia.
- Evidências.
- Hipóteses e conclusões.
- Ação executada e resultado.
- Lacunas da investigação.
- Sugestões de prevenção.

Diferencie fatos observados de interpretações.

Permita revisar e publicar tarefas preventivas no Jira, mantendo vínculo com o incidente original.

INTERFACE

Construa uma interface com:

- Lista de incidentes e estados.
- Visão do incidente.
- Linha do tempo da investigação.
- Mapa simples de dependências e serviços afetados.
- Evidências navegáveis.
- Hipóteses e contradições.
- Proposta de ação e resultado.
- Histórico e post-mortem.
- Área separada para controlar o laboratório.

Priorize uma experiência compreensível e uma demonstração visual consistente. Exiba estados vazios, carregamento e falhas reais.

AVALIAÇÃO

Compare:

1. Regras simples.
2. LLM recebendo evidências fixas.
3. LLM usando ferramentas.

Use cenários de desenvolvimento separados dos de teste, com variações de carga e falha.

Inclua sistema saudável, dados incompletos e sintomas semelhantes produzidos por falhas diferentes.

Meça:

- Identificação do componente afetado.
- Adequação da hipótese.
- Referências válidas.
- Afirmações sem suporte.
- Reconhecimento de informação insuficiente.
- Número de consultas.
- Duração.
- Tokens e custo estimado, com preços configuráveis.
- Resultado das ações.

Crie replay sobre snapshots de evidências para comparar modelos e prompts. Diferencie esses replays das avaliações completas no ambiente ativo.

Não use exclusivamente outro LLM como avaliador.

DESENVOLVIMENTO SEM CREDENCIAIS

Forneça:

- .env.example sem segredos.
- Adaptadores locais para Telegram, Jira e LLM.
- Respostas simuladas claramente identificadas.
- Execução do laboratório sem serviços externos.
- Documentação para ativar as integrações reais.

Não invente credenciais nem resultados de integrações não executadas. Não envie mensagens nem crie tickets reais durante os testes sem configuração e autorização explícitas.

FORMA DE TRABALHO

1. Inspecione o diretório e leia instruções locais antes de alterar arquivos.
2. Registre um plano de implementação e decisões arquiteturais concisas.
3. Implemente por entregas verticais executáveis.
4. Comece pelo laboratório e uma falha reproduzível.
5. Valide a observabilidade antes de implementar a investigação.
6. Adicione IA com evidências fixas antes do fluxo com ferramentas.
7. Acrescente aprovação, remediação e integrações.
8. Finalize interface, avaliação e documentação.

Prossiga autonomamente nas decisões reversíveis. Não peça confirmação a cada etapa.

Quando faltar credencial, continue com o adaptador local. Quando faltar uma preferência, escolha um padrão razoável e documente.

Explique brevemente as decisões que me ajudam a aprender, sem transformar cada alteração em uma aula extensa.

Execute verificações apropriadas. Não declare sucesso em algo que não foi testado.

Ao concluir cada marco, informe:

- O que funciona.
- Como executar.
- O que foi verificado.
- Limitações e próximo marco.

ENTREGA FINAL ESPERADA

Um repositório que outra pessoa consiga executar com instruções claras, incluindo:

- Inicialização local documentada.
- Cenários reproduzíveis.
- Dashboards provisionados.
- Investigação com evidências.
- Aprovação pelo Telegram.
- Tickets no Jira.
- Remediação limitada ao laboratório.
- Verificação da recuperação.
- Post-mortem.
- Avaliação reproduzível.
- README com arquitetura, decisões e limitações.
- Roteiro de demonstração de 3 a 5 minutos.

Comece inspecionando o ambiente, registre o plano e implemente a primeira entrega funcional. Não tente gerar todo o sistema de uma vez.