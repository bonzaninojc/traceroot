# Apresentação TraceRoot

A nova página fica em `showcase/dist`, independente do painel de operação.
Para rodar localmente, consulte `showcase/README.md`. O projeto principal não
foi reiniciado nem modificado para esta apresentação.

A identidade e o movimento foram trabalhados a partir das skills apple-design,
emil-design-eng e choreograph de https://github.com/emilkowalski/skills.
As decisões e a timeline de animação estão em `showcase/DESIGN.md`.

Verificação realizada no navegador:
- Composição e ausência de rolagem horizontal nas larguras de 390 e 1440 px.
- Menu mobile e navegação por âncoras.
- Aprovação e rejeição na demonstração; aprovação segue para execução e resultado.
- Troca rápida entre Logs e Traces, mantendo a última seleção.
- Card Jira chegando a Done por acionamento de teclado.
- Detalhes técnicos em diálogo nativo, com fechamento e devolução de foco.
- Vídeo tocando, readyState 4, sem erro e com largura nativa de 1920 px.
- Escape fecha o vídeo e interrompe a reprodução.
- Nenhum erro de execução registrado no console consultado.
- Viewport de teste restaurado ao padrão ao terminar.

JavaScript conferido por `node --check`; HTML conferido quanto a IDs, âncoras
e existência dos arquivos locais. O suporte a movimento reduzido está em CSS e
nos controles JS; não foi testado em aparelho físico. A demonstração não chama
serviços reais e o vídeo só é carregado quando o visitante solicita reprodução.

Versão fonte enviada ao Sites: 2d86a58b8be6a42f8fcadb94137ab2bf689717a9.
O serviço aceitou a publicação privada e retornou status pending/publication_stage
publishing. O link retornado é:
https://traceroot-apresentacao.raremongoose6.chatgpt.site
Esse registro não afirma que a publicação assíncrona já terminou.
