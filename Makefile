.PHONY: backend frontend test-backend test-frontend train docker

backend:
	./scripts/run-backend.sh

frontend:
	./scripts/run-frontend.sh

test-backend:
	cd backend && PYTHONPATH=../shared:. ../.venv/bin/pytest -q

test-frontend:
	cd frontend && npm run test && npm run typecheck && npm run lint && npm run build

train:
	.venv/bin/python ml/train.py --epochs 3 --hgb-sample 500000

docker:
	docker compose up --build
