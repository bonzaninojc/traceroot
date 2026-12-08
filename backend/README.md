# Backend TraceRoot

FastAPI + Pydantic + LangGraph + SQLAlchemy, PostgreSQL no Compose e SQLite nos
unit tests. Ollama é o provedor padrão. APIs e exemplos em `/docs` na porta 18000.

`app/tools.py` é o catálogo de leitura do investigador. `executor/` é separado e
não é importado pelo grafo. A imagem do backend não inclui cenários ou avaliação.
O roteador `/api/lab` é exclusivo da interface do operador e não é ferramenta LLM.

`alembic upgrade head` aplica o schema versionado no startup. Acrescente uma revisão
para cada mudança; não edite a revisão inicial depois de adotada em outro ambiente.

`make test-backend` roda testes de domínio. `make test-executor` roda os testes do
executor com mount explícito de código no container de teste. Estes testes não usam
Ollama, Telegram ou Jira reais. Veja o README principal para testes ativos separados.
