# Validação da entrega M1

Executada em **20/11/2026, America/Sao_Paulo**, Mac ARM64, Docker Engine 29.4.0
via OrbStack e Compose 5.1.2. Java do host: 17; build/runtime do laboratório: 21.

## Resultados executados

- Manifest de todas as sete imagens consultado: variante linux/arm64 disponível.
- `docker compose config --quiet`: passou.
- `docker compose build`: reactor completo passou com **6 testes JUnit**, sem
  falhas (3 em common e 3 no simulador). O build final voltou a executar os testes.
- `docker compose up -d --build`: oito containers iniciados.
- `docker compose exec -T prometheus promtool check config /etc/prometheus/prometheus.yml`:
  configuração e arquivo de regras válidos, uma regra encontrada.
- `docker compose exec -T alloy /bin/alloy validate /etc/alloy/config.alloy`: passou.
- `python3 tests/smoke.py`: **PASS**, saída real abaixo.

```json
{
  "result": "PASS",
  "checks": [
    "healthy", "timeout", "5xx", "alternate", "restore", "metrics", "alert",
    "histogram", "logs", "distributed_trace", "dashboard"
  ],
  "traceId": "8fc39c5a4227b5ac733343df4055522b"
}
```

Durante os 40 s de tráfego no cenário de erro, foram registrados **670 pedidos,
670 respostas 502**, p95 observado pelo gerador de **0,0255 s**. Esse p95 descreve
as respostas de erro imediato; não é o p95 do cenário de lentidão. O teste de
lentidão exigiu pedido 502 com duração entre 0,7 e 2,5 s. O teste aguardou o alerta
OrdersHighErrorRate no estado firing e, após restauração, pedido 201.

A validação de correlação partiu de um log order_created do Loki, extraiu trace_id
e recuperou um trace no Tempo contendo os recursos orders, payments e provider.
O trace citado é efêmero: a retenção é 48h. O dashboard foi verificado pela API do
Grafana com o UID traceroot-lab; não foi realizada revisão visual pelo navegador.

Logs completos da execução local em `.runtime/build.log` e `.runtime/smoke.log`;
resultado estruturado em `.runtime/smoke-result.json`. Esses arquivos são ignorados
pelo Git. Reexecute `make test` para produzir novas evidências.

## Ajustes descobertos durante os testes

1. Alloy exige scrape_timeout menor ou igual ao intervalo; fixados 2 s e 5 s.
2. A porta 3000 já pertencia a outro projeto; Grafana usa 3300.
3. localhost resolveu para IPv6 e alcançou outro processo Java na porta 8080;
   scripts e instruções usam explicitamente 127.0.0.1, como os binds do Compose.
4. A troca atômica do controle em bind mount pode chegar ao container após a
   primeira requisição; o smoke test aguarda o comportamento esperado com prazo
   limitado, inclusive na restauração.

## Versões verificadas

| Componente | Versão |
| --- | --- |
| Maven / build JDK | 3.9.11-eclipse-temurin-21 |
| Runtime Java | eclipse-temurin 21.0.9_10-jre |
| Spring Boot | 3.5.7 |
| OpenTelemetry Java Agent | 2.21.0 |
| Alloy | 1.11.2 |
| Prometheus | 3.7.3 |
| Loki | 3.5.7 |
| Tempo | 2.9.0 |
| Grafana | 12.2.1 |

As imagens de observabilidade efetivamente executadas foram inspecionadas como
arm64. As bases Java foram verificadas nos manifests e usadas pelo BuildKit.

## Limites desta verificação

Este é um laboratório local, com dados sintéticos e persistência somente dos
sinais. Os pedidos não persistem. Não foram testados AMD64, longa duração, pressão
de memória ou segurança de produção. Pool JDBC, deploys, investigação automática,
React, PostgreSQL, LLM, Jira, Telegram, aprovação, remediação e avaliação comparativa
pertencem aos marcos seguintes. Nenhum ticket ou mensagem real foi criado.
O script privado restaura a saúde, mas não é uma ação do futuro executor aprovado.
A recuperação observada não constitui confirmação de causa raiz.
