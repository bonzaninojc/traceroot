# TraceRoot — design e movimento

Direção: uma apresentação editorial de produto, com sistema tipográfico nativo,
superfícies claras, contraste em carvão e verde como acento de investigação.

Referências de trabalho efetivamente consultadas:
- https://github.com/emilkowalski/skills/blob/main/skills/apple-design/SKILL.md
- https://github.com/emilkowalski/skills/blob/main/skills/emil-design-eng/SKILL.md
- https://github.com/emilkowalski/skills/blob/main/skills/choreograph/SKILL.md

## Timeline

| Elemento | Papel | Início | Duração | Movimento | Relação |
| --- | --- | --- | --- | --- | --- |
| Título da abertura | Lead | 0 ms | 900 ms | opacity + translateY 17 px | Primeiro ponto de leitura |
| Texto de apoio | Support | 100 ms | 800 ms | opacity + translateY 17 px | Sobrepõe a entrada do título |
| CTAs | Support | 170 ms | 650 ms | opacity + translateY 17 px | Sobrepõem o apoio; clicáveis durante a entrada |
| Ilustração | Decoration | 220 ms | 1000 ms | opacity | Revelação independente, sem escalonar filhos |
| Conexão do sinal | Support | 650 ms | 1800 ms | desenho de traço SVG | Explica o caminho dos sinais; execução única |
| Seções | Lead por seção | primeira interseção | 800 ms | opacity + translateY 24 px | Uma entrada por container |
| Troca de etapa | Lead | clique | 230 ms | opacity | Texto e visual mudam juntos |
| Decisão de aprovar | Lead | clique | imediato | troca de estado | Autoriza apenas a demonstração local |
| Card Jira | Lead | clique | 480 ms por destino | transform | Movimento entre colunas com alvos canceláveis |
| Dialogs | Lead | clique | 260 ms | opacity + translateY + scale .98 | Superfície única; filhos já presentes |
| Núcleo TraceRoot | Decoration | ponteiro fino | mola 160 / 25 | transform | Parte do valor atual; sem loop em repouso |

## O que não se move

- Navegação: é uma referência espacial persistente.
- Elementos internos de cartões: uma entrada por container mantém a unidade.
- Fundo: permanece estático para não disputar atenção.
- Ações por teclado nos tabs: o conteúdo muda diretamente.
- Valores e textos de evidência: permanecem estáveis, sem contadores decorativos.

## Feel check

Abertura: observar o intervalo de 0–1 segundo para ver título e apoio chegarem
como uma onda curta. Fluxo: alternar rapidamente entre etapas, aprovar e rejeitar;
a operação não deve deixar conteúdo antigo montado. Jira: clicar novamente
antes do movimento terminar; o alvo deve mudar sem acumular temporizadores.
Fechar vídeo por Escape deve interromper a reprodução e devolver o foco.

## Revisão

| Antes | Depois | Motivo |
| --- | --- | --- |
| Textos auxiliares pequenos | Explicações principais em 16 px | Leitura em desktop e mobile |
| Frases sem espaço após br oculto | Espaços preservados | Evita palavras coladas nos breakpoints |
| Ilustração ultrapassando tablet | Escala ajustada no breakpoint | Mantém a composição sem rolagem horizontal |
| Simular aprovação sem contexto | Rótulo ilustrativo e pausa na decisão | Distingue a página do backend real |

As animações respeitam prefers-reduced-motion e a navegação mantém foco visível.
O vídeo é carregado somente por demanda e usa controles nativos. Nenhum serviço
real do TraceRoot é chamado por esta apresentação.
