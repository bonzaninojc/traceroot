# Validação do acompanhamento do fluxo

O detalhe do incidente apresenta seis etapas: registro, investigação, aprovação,
execução, verificação e rascunho de post-mortem. As etapas internas da investigação
podem ser expandidas. Eventos e propostas persistidos determinam o estado; o painel
consulta atualizações a cada quatro segundos.

## Verificação realizada

- 20 testes de projeção passaram no Node do build Docker, cobrindo fila, execução,
  falhas, aprovação, expiração, rejeição, novas investigações e reversões,
  observação, resultados e entregas das integrações.
- TypeScript e build Vite passaram.
- A interface foi conferida no navegador com registros existentes de recuperação,
  rejeição e falha da investigação. Os estados em andamento foram verificados nos
  testes de projeção, sem iniciar um novo incidente.
- Somente o container frontend foi reconstruído e reiniciado. Esta validação não
  criou tickets nem enviou mensagens ao Telegram.

O contador de observação aguarda a confirmação do backend, mesmo quando chega a
zero. Falhas de atualização preservam o último estado e exibem um aviso. O histórico
de entrega ao adaptador não comprova, por si só, uma entrega externa real.
