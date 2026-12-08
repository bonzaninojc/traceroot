# Painel TraceRoot

React 19, TypeScript, Vite; build com lockfile e nginx no Compose. `make up` serve
em http://127.0.0.1:5180, com proxy `/api` para o backend. Não há dados falsos na
interface; dados sintéticos vêm dos serviços e dos adaptadores locais identificados.

Para desenvolvimento: `npm ci`, `npm run dev` nesta pasta com backend ativo na
porta 18000. `npm run build` confere TypeScript e gera os assets. Sem fontes CDN.
A chave local pode ser configurada pelo botão de chave no cabeçalho.

O detalhe do incidente contém o acompanhamento do fluxo e as etapas internas do
grafo. O estado vem dos eventos e propostas do backend, atualizado a cada 4 s.
O contador de observação não confirma recuperação; ele aguarda o resultado do
backend. Novas propostas/reversões não reutilizam aprovações ou resultados anteriores.
As entregas Jira/Telegram aparecem separadamente e falhas de atualização deixam
explícito que o painel está mostrando o último estado recebido.

`npm test` executa os testes de projeção do fluxo (Node 22.18+). O build Docker já
executa esses testes antes de TypeScript/Vite. A alteração é somente na interface:
não inicia incidentes nem envia mensagens ou cria tickets durante a verificação.
