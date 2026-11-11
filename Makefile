.PHONY: up seed test backend-test frontend-test e2e down benchmark evidence
up:
	docker compose up --build -d
seed:
	docker compose exec -e DEMO_PASSWORD='Synthetic-Demo-2026!' backend python -m app.seed_demo_tr
backend-test:
	docker compose --profile benchmark up -d --wait benchmark-db
	docker compose --profile test up -d --wait test-db
	cd backend && ../.venv/bin/python -m pytest -q
frontend-test:
	cd frontend && npm run build && npm test
e2e:
	cd backend && PYTHONPATH=. ../.venv/bin/python tests/prepare_e2e.py
	cd frontend && npm run test:e2e
test: backend-test frontend-test e2e
down:
	docker compose --profile test --profile benchmark down

.NOTPARALLEL:

benchmark:
	docker compose --profile benchmark up -d --wait benchmark-db
	cd backend && ../.venv/bin/python -m app.benchmark --output ../docs/benchmarks --repeats 3 --budget-seconds 2
evidence:
	cd frontend && node scripts/capture-pre-report.mjs
