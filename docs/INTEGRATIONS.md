# Ativar integrações reais

A execução padrão usa Ollama real local e Jira/Telegram **locais simulados**.
Nenhuma credencial externa é necessária para o fluxo completo do laboratório.
O botão de aprovação local usa a chave do operador da API, não finge identidade Telegram.

## Telegram

Crie seu bot no BotFather e identifique os IDs numéricos do usuário e chat permitidos.
Mantenha token em `.env`, nunca no Git, logs ou screenshots. Não reutilize bot com
webhook ativo: getUpdates usa long polling; remova o webhook na administração do bot.
Configure `TELEGRAM_MODE=real`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_USER_ID`,
`TELEGRAM_CHAT_ID`. Leia o conteúdo das propostas locais antes de habilitar envio.

Quando você autorizar os envios reais, configure `ALLOW_EXTERNAL_WRITES=true` e
recrie backend com `docker compose up -d backend`. Esse valor é a autorização de
execução real; não é ativado automaticamente pelos testes. No modo real, a API de
aprovação local recusa cliques: aprove no Telegram autorizado. O offset é durável.

O callback carrega um UUID de proposta imutável; usuário/chat, expiração, versão
persistida e estado são revalidados. Detalhes não aprovam. Mensagens antigas e
cliques repetidos não causam nova execução. Expiração não implica consentimento.

## Jira Cloud

Configure `JIRA_MODE=cloud`, URL HTTPS do site, email, API token, project key e tipo
de issue em `JIRA_ISSUE_TYPE`. Não há nome fixo de status. `JIRA_TRANSITIONS` mapeia
estado interno para ID de transição disponível no seu workflow, por exemplo
`{"recovered":"31"}`. IDs ilustrativos devem ser substituídos pelos do seu projeto.
Campos obrigatórios extras de workflows personalizados ainda exigem extensão do
adaptador; o padrão usa summary, description em ADF, project, issue type e labels.

Habilite `ALLOW_EXTERNAL_WRITES=true` apenas após autorizar criação/atualização no
projeto real. O incidente guarda o mapeamento e uma label estável de correlação.
Tarefas preventivas são publicadas após revisão na interface e incluem referência
ao ticket original. Falha Jira não reverte a investigação nem a ação local.

## Reconciliação

A caixa de integrações mostra `ambiguous` quando não é possível saber se uma API
recebeu a escrita. Não há retry automático de uma escrita incerta. Verifique o
serviço externo e corrija o mapeamento/entrega após revisão; não apague outbox para
forçar reenvio. No Jira, uma nova sincronização busca a label antes de criar e não
cria se há uma tentativa anterior ambígua sem ticket encontrado. A reconciliação
operacional manual ainda não possui formulário dedicado na interface.

## Ollama

Use `ollama serve` nativo no Mac, com `OLLAMA_MODEL` correspondente a um modelo
instalado (`ollama list`). O padrão usa o 14B já disponível neste ambiente. Um modelo
menor pode ser mais rápido, mas sua adequação deve ser avaliada nos replays. Não há
fallback silencioso quando Ollama está fora do ar. `LLM_MODE=local` seleciona um
baseline identificado e deve ser escolhido explicitamente para operar sem modelo.

O Compose usa `http://host.docker.internal:11434`. Essa conexão foi testada no
OrbStack. Em outro runtime, confira a resolução/acesso ao host; não exponha Ollama
publicamente para resolver conectividade. A API `/api/config` exibe a saúde e digest.

Alternativa CPU, sem Ollama no host:

```sh
OLLAMA_URL=http://ollama:11434 OLLAMA_MODEL=qwen2.5:3b docker compose --profile ollama-cpu up -d --build

docker compose --profile ollama-cpu exec ollama ollama pull qwen2.5:3b
```

Essa alternativa exige download e não foi exercitada neste Mac; o suporte ARM64 da
imagem foi verificado. CPU pode exceder os limites de tempo de inferência. Tags de
modelos podem mudar: registre o digest observado para comparar resultados.

## Conferir credenciais antes do primeiro teste real

```sh
python3 scripts/check_integrations.py
```

O comando usa somente consultas de leitura: autenticação Jira, projeto, tipos de
item, permissões e bot/chat Telegram. Não cria tickets, não envia mensagens e não
altera ALLOW_EXTERNAL_WRITES. Tokens e email não aparecem na saída. O resultado
esperado é `ok: true` para Jira e Telegram. Ele funciona mesmo com o backend parado.

Para testar escrita de verdade, habilite `ALLOW_EXTERNAL_WRITES=true` no `.env`,
suba a stack e crie um incidente NOVO pelo laboratório. Não reutilize tickets com
prefixo LOCAL de execuções simuladas. Os testes `make test-integration` e
`make test-ollama-live` exigem adaptadores locais; para contas reais use o painel,
com aprovação humana no Telegram. Mantenha tráfego durante a observação e gere
uma nova carga antes de aprovar a reversão, caso a carga anterior já tenha acabado.

## Relatórios legíveis e notificações sem proposta

O Jira recebe título curto e descrição em seções: resumo, motivo da abertura,
hipóteses com referências, lacunas, ação e próximos passos. Origem manual não é
apresentada como alerta automático. Evidências insuficientes não comprovam saúde.
Relatório, evidências coletadas (incluindo logs disponíveis), cronologia e propostas
seguem em um anexo `.txt`; não se trata de exportar todo o Loki. Cada versão
diagnóstica tem nome com hash; a sincronização consulta os anexos existentes para
evitar duplicar um mesmo arquivo. É necessária a permissão `CREATE_ATTACHMENTS`.

Conclusões sem proposta também geram mensagem informativa no Telegram, sem botões
de aprovação. Conclusões com proposta mantêm a mensagem de aprovação vinculada à
versão exata, sem aviso de conclusão duplicado. Resultados da observação recebem
um resumo em português. O teste de credenciais é somente leitura, não comprova
a entrega de uma mensagem. IDs numéricos continuam sendo usados para envio e
autorização; username não substitui esses IDs.

O upload usa multipart com o cabeçalho documentado pela Atlassian:
https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-attachments/
O mapeamento do ticket é salvo antes do upload. Uma falha de anexo fica visível na
outbox e exige reconciliação; não há reenvio automático de escritas incertas.

Validação desta alteração: 27 testes pytest passaram (incluindo envio informativo,
propostas sem aviso duplicado, multipart, deduplicação de anexo e preservação do
mapeamento em falha de upload). No incidente existente
`0e4fa45d92f44f56b135d34b58067b5a`, o ticket `KAN-4` foi atualizado e a leitura
posterior confirmou sete seções e um anexo técnico de 14.984 bytes. O Telegram
real aceitou o aviso de conclusão no chat privado configurado, com recibo de
mensagem 4 registrado na entrega. Esse recibo confirma aceitação pela API, não
leitura pelo destinatário. Não foi criada nova investigação nem executada ação
de remediação para esta validação.

## Retorno dos botões e acompanhamento da execução

Detalhes enfileira uma mensagem completa no chat autorizado, deduplicada pelo ID
numérico da atualização Telegram. Não aprova a proposta e não repete o teclado de
aprovação. O aviso answerCallbackQuery é apenas a confirmação visual do clique;
os detalhes completos usam sendMessage, conforme a API oficial:
https://core.telegram.org/bots/api#answercallbackquery

A decisão grava confirmação Telegram na mesma transação que aprovação/rejeição.
Cliques repetidos não repetem decisão, confirmação ou execução. Falha de resposta
a um callback expirado não impede o avanço do cursor nem perde a mensagem durável.
Identidade do usuário, chat, versão, prazo e estado continuam sendo revalidados.

A execução notifica tanto a troca seguida de observação quanto o bloqueio por
pré-condições ou resultado desconhecido. Os bloqueios distinguem validade,
tráfego insuficiente, métricas indisponíveis e ausência de degradação atual. A
notificação final usa uma chave de deduplicação distinta da sincronização Jira.
O painel também interpreta o histórico antigo com zero pedidos e explica como
retomar: gerar carga, aguardar métricas, criar nova proposta e aprovar nova versão.
O estado needs_review é uma parada para revisão, não uma execução em andamento.

Validação do retorno de aprovação: 50 testes pytest e 21 testes de projeção do
frontend passaram; TypeScript/Vite também passaram. Os novos testes cobrem
Detalhes durável sem aprovação, autorização de chat/usuário, confirmação única,
callback expirado sem travar cursor, bloqueio sem tráfego sem chamada ao executor,
observação após troca e entrega final distinta do Jira.

No incidente db8c759929ca440e82a25ab78cf2ce33, a aprovação histórica foi confirmada
às 15:01:22 do painel; a revalidação às 15:01:23 tinha zero pedidos no último minuto.
O estado not_applicable foi preservado. Foram enviados os avisos que faltavam de
aprovação, bloqueio e detalhes, aceitos pela API Telegram com recibos 7, 8 e 9.
KAN-5 foi atualizado com o motivo do bloqueio; o painel foi conferido no navegador.
Não houve nova proposta, nova aprovação, troca de rota ou nova carga nessa
validação. O título curto substitui a sentença truncada; o relatório integral
continua preservado nas evidências e no anexo técnico.

## Mensagens do Telegram para leitura humana

As mensagens usam HTML nativo do Telegram: títulos em negrito, blocos curtos e
ícones de estado. Todo texto dinâmico é escapado e o limite de texto visível é
aplicado em unidades UTF-16 antes da montagem, sem cortar tags ou entidades. O
formato segue https://core.telegram.org/bots/api#html-style.

A aprovação mostra identificação curta, volume aproximado, percentual de falha,
hipótese, ação com principal/alternativo em português, efeito esperado, reversão,
escopo e prazo no horário de Brasília (UTC−3). IDs completos, versão, referências,
métricas brutas e pré-condições ficam em Detalhes técnicos. Métricas ausentes não
são convertidas em indicação de saúde. Propostas antigas continuam legíveis pelo
formato de impacto persistido; propostas novas incluem as métricas estruturadas.

O callback d:<proposal_id> permanece compatível com as mensagens antigas.
Confirmações, observação, bloqueios e resultados também oferecem esse botão,
quando vinculados a uma proposta. Aprovar/rejeitar continuam aparecendo apenas na
mensagem da proposta, com os mesmos IDs imutáveis; abrir detalhes não aprova nada.

## Colunas do board e movimentação automática

`JIRA_STATUS_MAP` vincula estados do TraceRoot a IDs dos status do Jira. Esses IDs
são distintos dos IDs de transição. A cada sincronização, o adaptador consulta o
status atual e as transições disponíveis, escolhe a que chega ao destino e confirma
o status após mover. Se já estiver no destino, não repete a transição.

Mapeamento do board KAN/1 verificado via API:

| TraceRoot | Coluna | ID do status |
| --- | --- | --- |
| queued | To Do | 10000 |
| investigating, executing, observing | In Progress | 3 |
| awaiting_approval, needs_review, failed | In Review | 10001 |
| recovered, completed | Done | 10002 |

`investigated` usa completed somente se a conclusão é healthy; dados insuficientes
ou degradação sem resolução permanecem em revisão. Uma nova proposta/reversão
retira o card de Done para In Review, exigindo nova aprovação. Recuperação observada
permite Done, sem alegar que a causa raiz foi confirmada.

A abertura, o início da investigação, propostas, decisões, execução, observação,
resultado, expiração e falha de investigação disparam sincronização. O início é
entregue antes da chamada ao Ollama. Sincronizações leem o estado mais recente;
etapas muito rápidas podem não permanecer visíveis no board. Tarefas preventivas
seguem fluxo próprio e não herdam o status do incidente.

`JIRA_TRANSITIONS` continua disponível para workflows que precisam fixar o ID da
transição. Quando ambos os mapas forem usados, seus destinos precisam concordar.
Ausência ou ambiguidade de transição fica visível como falha da integração; não
interrompe a investigação e não causa repetição automática de escrita incerta.

Referência da API: https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/

Validação da esteira Jira: 72 testes pytest passaram. A consulta ao board 1
confirmou os status 10000, 3, 10001 e 10002 nas quatro colunas; as transições
observadas foram 11, 21, 31 e 41, respectivamente. O mapeamento local foi aplicado
no backend e os cards reais vinculados foram sincronizados. Leituras posteriores
na API confirmaram KAN-4 e KAN-5 em In Review e KAN-6 em Done. As três entregas
ficaram sent. Os demais tickets do projeto não foram modificados. Não houve
criação de incidente, envio Telegram ou execução de remediação nesta validação.
