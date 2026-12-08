# Apresentação TraceRoot

Página estática independente do painel de operação. Sem framework, CDN, fontes
externas, chaves de API ou chamadas às integrações reais. Os dois cenários interativos usam dados ilustrativos e permitem comparar a aprovação com a rejeição.

## Abrir localmente

Na raiz do repositório:

```sh
python3 -m http.server 5181 --bind 127.0.0.1 --directory showcase/dist
```

Abra http://127.0.0.1:5181. O painel operacional permanece na porta 5180.

## Conteúdo

- `dist/index.html`: narrativa, seções, metadados e diálogos.
- `dist/style.css`: identidade visual, breakpoints e movimento reduzido.
- `dist/app.js`: simulação de incidentes, abas, mola do núcleo e card Jira.
- `dist/assets`: favicon do TraceRoot.
- `DESIGN.md`: skills aplicadas e decisões de movimento.

O diretório dist pode ser servido por qualquer hospedagem estática. O manifesto
`.openai/hosting.json` guarda a identidade do Site criado para a apresentação.
Os dados de execução, .env e backend não fazem parte deste pacote.
