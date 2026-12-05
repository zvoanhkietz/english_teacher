.PHONY: setup dev start speech test test-models lint typecheck fake

setup:            ## install Python + web deps and pre-download models
	cd server && uv sync
	cd web && pnpm install
	cd server && uv run python ../scripts/download_models.py

dev:              ## server + Vite dev UI, opens Chrome
	./scripts/dev.sh dev

start:            ## build UI and serve everything from :8787
	./scripts/dev.sh start

speech:           ## the models alone, as a service on :8790 (the app uses it when TUTOR_SPEECH_URL=http://127.0.0.1:8790)
	cd server && uv run --frozen python -m tutor.speech.main

fake:             ## server with fake engines (no models, no Claude) for UI work
	cd server && TUTOR_FAKE=1 uv run python -c "from tutor.config import Settings; from tutor.main import create_app; import uvicorn; uvicorn.run(create_app(Settings(_env_file=None, fake=True)), host='127.0.0.1', port=8787)"

test:             ## fast tests (no models)
	cd server && uv run pytest --cov=tutor --cov-fail-under=80 -q
	cd web && pnpm -s test:coverage

test-models:      ## real models + Claude on the developer (Team) login; never reads .env
	cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run pytest -m models tests/models -q

lint:
	cd server && uv run ruff check . && uv run ruff format --check . && uv run mypy src
	cd web && pnpm -s lint && pnpm -s typecheck
