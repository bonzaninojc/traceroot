# ADR 0001 — Laboratório observável antes da IA

Estado: aceito para M1.

Três processos Spring Boot se comunicam por HTTP síncrono: pedidos → pagamentos →
provedor. O simulador oferece principal e alternativo, mas pagamentos usa somente
principal neste marco. Não há troca automática: ela depende do catálogo aprovado
em M3. Pedidos são sintéticos e não persistidos; não há banco nem pool JDBC ainda.

Java 21 roda no container porque o host tem Java 17. Spring Boot 3.5.7 fornece
logging JSON nativo e suporta Java 21. Maven 3.9.11 fixa o ambiente de build. Tags
exatas, sem latest, e manifests ARM64 foram consultados no registro. Tags não são
imutáveis; endurecimento com digests e varredura de dependências fica pendente.
As versões são uma base reproduzível, não uma afirmação de atualização de segurança.

Micrometer produz métricas HTTP/JVM. Alloy faz scrape e remote_write para
Prometheus. OTel Java Agent produz e propaga traces; exportação de métricas e logs
OTel está desligada para evitar duplicidade. JSON em volume compartilhado é lido
por Alloy e enviado ao Loki, sem acesso ao socket Docker. trace_id/span_id são
inseridos pelo agente no MDC. Grafana provisiona fontes e dashboard.

Timeout de pagamentos: 800 ms; do pedido: 2500 ms. Uma falha de transporte vira
504 no pagamento e 502 no pedido (o pedido recebeu uma resposta HTTP de erro).
Transportes e timeouts compartilham categoria; logs não afirmam que todo erro de
transporte é timeout. Sem retries para evitar amplificação e cobrança duplicada.

O controle da falha é um arquivo em .runtime/control, substituído atomicamente pelo
CLI privado. Bind mounts no Docker para Mac podem propagar a alteração com
pequeno atraso; os testes aguardam o comportamento observado com prazo limitado.
Só o simulador recebe esse mount. Não há API de consulta do cenário.
O futuro backend não terá mount do repositório, controle ou evaluation, nem acesso
à rede lab. Essa fronteira ainda é requisito de M2, não isolamento comprovado de um
investigador existente. Logs contêm sintomas, nunca nome de cenário/gabarito.

Portas publicadas em loopback, dados e credenciais exclusivamente locais. Containers
Java usam usuário padrão da imagem neste marco; endurecer permissões do volume e
usuário não-root antes de qualquer ambiente compartilhado. Orçamento máximo da
stack é cerca de 4,2 GiB, além do build e overhead do runtime Docker.

## Fontes oficiais consultadas

- https://docs.spring.io/spring-boot/3.5/system-requirements.html
- https://docs.spring.io/spring-boot/3.5/reference/features/logging.html
- https://opentelemetry.io/docs/zero-code/java/agent/getting-started/
- https://opentelemetry.io/docs/zero-code/java/spring-boot-starter/
- https://grafana.com/docs/alloy/latest/set-up/install/docker/
- https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.file/
- https://grafana.com/docs/tempo/latest/set-up-for-tracing/instrument-send/set-up-collector/grafana-alloy/

A documentação online evolui; a compatibilidade efetiva das versões fixadas é
verificada pelo build e smoke test registrados em docs/VALIDATION.md.
