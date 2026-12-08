.PHONY: prepare up down test traffic scenario restore logs
prepare:
	python3 scenarios/lab.py prepare
up: prepare
	docker compose up -d --build
# Não remove volumes; preserva evidências para inspeção.
down:
	docker compose down
test:
	python3 tests/smoke.py
traffic:
	python3 scenarios/lab.py traffic --seconds 60
scenario:
	python3 scenarios/lab.py run --scenario slow-primary --seconds 60
restore:
	python3 scenarios/lab.py restore
logs:
	docker compose logs --tail=60

# Testes unitários usam adaptadores locais mesmo quando .env habilita contas reais.
TEST_ENV = -e JIRA_MODE=local -e TELEGRAM_MODE=local -e ALLOW_EXTERNAL_WRITES=false -e JIRA_STATUS_MAP='{}' -e TELEGRAM_USER_ID=local-operator -e TELEGRAM_CHAT_ID=local-chat

.PHONY: test-backend test-integration test-ollama evaluate
test-backend:
	docker compose run --rm --no-deps $(TEST_ENV) -v "$(CURDIR)/backend/tests:/app/tests:ro" backend python -m pytest -q
test-integration:
	python3 tests/integration_v2.py
test-ollama:
	python3 tests/ollama_smoke.py
evaluate:
	python3 evaluation/replay.py --split dev

.PHONY: test-executor
test-executor:
	docker compose run --rm --no-deps $(TEST_ENV) -v "$(CURDIR)/executor:/executor:ro" -v "$(CURDIR)/backend/tests:/app/tests:ro" backend python -m pytest -q tests/test_executor.py

.PHONY: test-ollama-live
test-ollama-live:
	python3 tests/ollama_live.py
