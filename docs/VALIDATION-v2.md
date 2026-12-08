# Validação v0.2 — Ollama e fluxo integrado

Executada em **20/11/2026, America/Sao_Paulo**, no Mac M4/ARM64, com Docker Engine
29.4.0 via OrbStack e Compose 5.1.2. Nenhum envio real a Jira ou Telegram ocorreu.

## Execuções que passaram

| Verificação | Evidência |
| --- | --- |
| Reactor Maven / Java 21 | **7 testes JUnit**, zero falhas: common (3), routing (1), provider (3) |
| Domínio, grafo e executor Python | **18 testes pytest** no total; comandos finais: 17 passaram e 1 foi pulado sem mount de executor, seguido de 1 teste do executor passando com mount explícito |
| TypeScript e bundle React | `tsc -b && vite build`, passou; Vite 7.3.8 |
| Dependências frontend | npm reportou **0 vulnerabilidades** após atualização de Vite; isso não é auditoria completa de segurança |
| Configuração Compose | `docker compose config --quiet`, passou |
| Regra Prometheus | `promtool test rules rule-tests.yml`, passou em três casos: degradação com volume, uma requisição isolada e saudável |
| Isolamento de arquivos do investigador | `/app/evaluation`, `/app/scenarios`, `/app/tests` e `/lab/control` ausentes na imagem final |
| Fluxo ativo com regras | `tests/integration_v2.py`, passou com aprovação concorrente, ação, recuperação, tarefa idempotente e reversão aprovada |
| Ollama / replay fixo | Inferência real, 1 chamada, referências válidas e classificação guardada |
| Ollama / replay com ferramentas | Inferência real, 2 chamadas, 4 consultas de replay, referências válidas |
| Ollama / sinais ao vivo | Alerta real criou incidente, 12 consultas, relatório validado, ação aprovada e recuperação observada |
| Pool HTTP | Pressão real: **10 requisições pendentes** para o pool de 2 conexões |
| Regressão isolada de configuração | Pedido retornou **502 em 0,8295 s**, sem carga concorrente de pool |
| Correlação após mudança de cliente HTTP | Log no Loki recuperou trace Tempo com orders/payments/provider |

Os testes pytest emitiram avisos de deprecação de dependências; não houve falhas
na execução final. O código de teste só é montado em containers de teste, não na
imagem em execução do investigador.

## Ollama realmente usado

- Servidor nativo instalado: **0.40.16**, com Metal identificado pelo próprio Ollama.
- Modelo existente: **qwen2.5-coder:14b**, Q4_K_M; nenhum modelo adicional foi baixado.
- Digest observado: `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`.
- Prompt: `v2-metric-guard`; hash registrado nos replays finais:
  `3cb2174208c9194bcd8ad501608c807303c37b0dd79c5528642cd27caacfdf7d`.
- Backend em Docker alcançou `host.docker.internal:11434` neste OrbStack.

| Execução real | Chamadas ao modelo | Consultas | Tokens de entrada / saída (somados) | Duração do grafo |
| --- | ---: | ---: | ---: | ---: |
| Replay fixo final | 1 | 0 | 667 / 446 | 52,52 s |
| Replay com ferramentas final | 2 | 4 de snapshot | 1.198 / 657 | 62,12 s |
| Investigação ao vivo | 2 | 12 ao vivo | 8.976 / 686 | 163,25 s |

Durações variam com contexto, cache e hardware. O custo estimado foi zero porque
os preços por token local estão configurados como zero; não inclui eletricidade,
amortização ou tempo de GPU. Somar tokens entre chamadas não significa que todos
estavam simultaneamente no contexto de uma chamada.

## Ciclos ativos persistidos

1. **Regras / local:** incidente `2a25d85683b9472aa0dc33fef98b5feb`, ticket
   `LOCAL-2a25d856`. Dois cliques concorrentes produziram uma aprovação e uma execução.
   Resultado da troca: `recovered`; reversão com outra proposta: `recovered`.
   O mapeamento do ticket permaneceu estável, post-mortem foi salvo e a mesma chave
   de tarefa preventiva não criou outra tarefa.
2. **Ollama / ao vivo:** incidente `45babe18d9a44924973ae5cb760c6653`, criado pelo
   detector Prometheus. Evidências: metrics, dependencies, runbook, deploys, traces,
   logs e trace individual. Ação e reversão terminaram `done / recovered`, com
   aprovações separadas; o processo de teste encerrou com código zero.
3. **Pool / configuração:** incidente `812f2183a505429dbd33ca2ca3a7817c`; pressão
   observada de 10 conexões aguardando. Proposta foi rejeitada pelo teste, sem ação.
   A regressão gerou evento `provider / lab-config-v2`; a verificação isolada mediu
   timeout do cliente, não apenas erro por lease do pool.

Trace de correlação pós-integração: `84dafbbfa75f090021a3485941ce6c8f`.
IDs de sinais são efêmeros pela retenção de 48 h. Estado final do laboratório:
principal configurado saudável, rota `primary`, tráfego interrompido. A stack ficou
ativa para revisão. Incidentes de tentativas falhas permanecem no histórico.

## O que os testes descobriram

- Uma corrida de cliques podia produzir 409 na duplicata, mesmo sem executar duas
  vezes. A decisão agora bloqueia o incidente, relê a proposta e usa update condicional.
- Medir apenas os caracteres brutos do payload não limitava JSON com escapes.
  O limite agora mede o JSON serializado final e preserva evidências parciais.
- Um relatório tentou colocar descrições de logs em campos de IDs. A validação
  bloqueou o resultado; o schema enviado ao decoder passou a enumerar só IDs existentes.
- O modelo descreveu erros altos mas escolheu `healthy`. Saúde e impacto observados
  passaram a vir das métricas; a opinião bruta fica em usage para avaliação.
- Traces completos traziam metadados desnecessários. A ferramenta mantém spans,
  relações, serviço, tipo, status, atributos HTTP relevantes e duração; o trace bruto
  continua no Tempo/Grafana. Logs e traces de busca têm limites configuráveis.
- Uma única requisição errada não deve gastar inferência. A regra agora exige ao
  menos 10 pedidos em 1 minuto, além de >20% de erros por 15 s; casos testados em promtool.
- Regerar post-mortem após nova ação não pode apagar revisão humana. O texto é
  preservado e uma nova sugestão fica na linha do tempo; verificado em teste de domínio.

## Avaliação e limites reais

O scorer determinístico foi executado na divisão test, separada de dev. O baseline
identifica degradação e insuficiência, mas não distingue adequadamente timeout,
pool e 5xx pelo texto da hipótese; o campo de palavras de hipótese expõe essa lacuna.
Os replays Ollama finais validaram os dois modos no snapshot de desenvolvimento.
**Não foi executada a matriz completa LLM × todos os casos test**, nem comparação
entre vários modelos. Isso não é benchmark de superioridade.

Referência existente não garante inferência correta: numa hipótese ao vivo, o
modelo confundiu o status recebido do upstream com o status devolvido pelo serviço.
Isso deve ser revisado como limitação semântica, mesmo quando IDs e formato passam.
Não há verificador geral de verdade nem causa raiz automaticamente confirmada.

Jira Cloud, Telegram real e imagem Ollama CPU não foram executados contra serviços
externos. Seus adaptadores e gates estão no código; testes reais exigem configuração
e autorização. AMD64, crash durante escrita, falhas de rede ambíguas, operação
prolongada e múltiplas réplicas não foram exercitados. Um worker é suportado.

## Artefatos locais e reprodução

- `.runtime/build-java-verified.log`, `.runtime/make-tests-verified.log`.
- `.runtime/integration-v2.json`, `.runtime/ollama-live.json` e logs associados.
- `.runtime/ollama-smoke.json`: resultado dos dois replays finais.
- `.runtime/lab-v2.json`, `.runtime/config-regression-verified.json`.
- `.runtime/evaluation-rules-test.json` e snapshots versionados em evaluation.

Arquivos `.runtime` são locais e ignorados pelo Git. Use os comandos do README
para produzir novas evidências; a fonte de verdade de sucesso é a execução com
código zero e seus checks, não a simples existência de um arquivo antigo.

## Revisão da interface

Verificada no navegador da aplicação: configuração saudável e rota primary na
área separada de laboratório, tráfego interrompido em português, Ollama conectado,
adaptadores locais identificados, caixa de entregas persistidas, incidente recuperado,
navegação de hipótese para E009 com spans reais e post-mortem editável com formulário
de tarefa preventiva. Captura local em `.runtime/traceroot-dashboard.jpg`.
Não foram testados todos os tamanhos de viewport nem acessibilidade com leitor de tela.
