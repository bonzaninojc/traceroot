# Pagamentos — erros ou latência em dependência

Serviços: orders, payments, provider. Sintomas: 5xx, latência, indisponibilidade.

1. Delimitar intervalo e medir tráfego, erros e p95 antes/durante o evento.
2. Abrir um trace de pedido com falha e seguir payments → provider.
3. Comparar status e duração: erro HTTP imediato difere de espera sem resposta.
4. Correlacionar os logs pelo trace_id. Não usar arquivo de controle de cenários.
5. Verificar se há dados suficientes; ausência de span não prova ausência de chamada.
6. Registrar fatos, hipótese, evidências contrárias e lacunas separadamente.

Um timeout observado localiza a espera e não explica por si só a origem da lentidão.
5xx identifica resposta malsucedida e não prova causa interna do provedor.
Trocar para alternativo requer proposta aprovada e executor do catálogo. O backend
revalida métricas atuais, expiração e rota antes de executar. Sem dados suficientes,
a ação não deve ocorrer. A reversão exige outra proposta e outra aprovação.
Somente o operador controla a injeção no laboratório; isso não é ferramenta do agente.
Recuperação após restauração não confirma automaticamente a causa raiz.
