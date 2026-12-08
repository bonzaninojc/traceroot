# Demonstração integrada — 3 a 5 minutos

Antes da gravação: `make up`, Ollama com modelo carregado, rota primary, nenhum
tráfego concorrente e alerta anterior limpo. Abra painel e Grafana. Integrações em
modo local, sem credenciais ou envio externo. O tempo depende do desempenho do LLM;
prepare um incidente previamente se a investigação ultrapassar o roteiro.

- **0:00–0:30:** mostrar painel, Ollama conectado e Telegram/Jira locais identificados.
  Explicar `orders → payments → provider` e aprovação humana obrigatória.
- **0:30–1:15:** na área Lab, selecionar 5xx e clicar em “Ativar falha e gerar tráfego”. Mostrar a regra
  Prometheus e o incidente criado pelo detector. Não abrir o controle ao investigador.
- **1:15–2:20:** enquanto o modelo investiga, mostrar etapas e sinais. Ao concluir,
  abrir um ID de evidência e um trace no Grafana. Explicar hipótese versus causa.
  Se `classification_adjusted=true`, mostrar que regras confrontaram o enum do LLM.
- **2:20–2:50:** revisar a ação exata, alvo, versão, expiração e reversão. Aprovar no
  Telegram local simulado (ou no chat real somente se você tiver habilitado envios).
- **2:50–4:15:** acompanhar execução e observação por 75 s com tráfego ativo.
  Mostrar resultado recuperado, métricas posteriores e atualização do mesmo ticket
  local, sem alegar confirmação de causa raiz.
- **4:15–5:00:** editar/salvar post-mortem e publicar uma tarefa preventiva revisada
  no Jira local. Mostrar histórico e outbox. Explicar replay versus avaliação ativa.

Depois: restaurar a saúde no Lab. Propor reversão e aprovar outra versão, mantendo
tráfego ativo durante a observação. A aprovação anterior não autoriza a reversão.
Não apresentar adaptadores locais como envios reais a Telegram/Jira.


## Detecção automática e novos episódios

No painel, “Ativar falha e gerar tráfego” aplica o cenário e inicia cinco minutos
de carga (ou mantém a carga que já está rodando). A ativação exige rota primary;
com alternate, restaure a saúde e aprove uma reversão antes de repetir. A API
continua aceitando ativação sem carga para scripts, com start_traffic=false.

O estado do detector aparece no Laboratório: aguardando tráfego, monitorando,
alerta registrado, aguardando operação em curso ou falha de consulta. Quando o
alerta OrdersHighErrorRate dispara, incidente, job e marcador do episódio são
registrados na mesma transação. O aviso Telegram e a abertura do Jira são
agendados antes da inferência. A conclusão atualiza o mesmo ticket e uma eventual
proposta exige aprovação. Um episódio contínuo produz um só incidente.

Incidentes needs_review antigos não impedem novos episódios. Uma investigação
ou operação ativa adia a criação de um novo incidente, sem consumir o episódio;
o detector volta a tentar enquanto o alerta continuar disparado. Para repetir a
demonstração, restaure a saúde e mantenha tráfego até o alerta limpar.

### Validação da correção do detector

- 37 testes pytest passaram, incluindo revisão antiga, deduplicação por episódio,
  adiamento sem perder alerta, reinício de episódio após normalização e ativação
  de carga pelo painel. Os 20 testes do frontend e o build TypeScript/Vite passaram.
- O teste ao vivo selecionou “Lentidão e timeout” e usou o botão do painel, sem
  criar incidente manual. A rota permaneceu primary e o tráfego produziu erros 502.
- O Prometheus disparou OrdersHighErrorRate. O detector criou
  `db8c759929ca440e82a25ab78cf2ce33` às 14:51:01 de 21/11/2026 (horário do painel).
- O Jira criou KAN-5 com anexo técnico; a API Telegram aceitou o aviso inicial
  (recibo 5). A investigação Ollama coletou nove evidências e concluiu às 14:53:49
  com dependency_degradation e proposta switch_provider para alternate.
- O mesmo ticket foi atualizado e a API Telegram aceitou a mensagem de aprovação
  (recibo 6). As quatro entregas ficaram sent. O incidente permaneceu
  awaiting_approval, com proposta pending; nenhuma aprovação ou remediação foi
  executada pelo agente durante esta validação. Aceitação pela API não comprova
  leitura da mensagem pelo usuário.
- A carga inicia por cinco minutos; se terminar antes da aprovação/observação,
  o operador deve reiniciá-la. A falha do principal continua sendo um controle
  explícito do laboratório.
