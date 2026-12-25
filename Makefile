COMPOSE = docker compose -f docker/docker-compose.yml

.PHONY: weights up demo down test

folders:
	@mkdir -p weights reports boxes

weights: folders  ## build the worker and download the model weights (about 1.5 GB)
	$(COMPOSE) build worker
	$(COMPOSE) run --rm --no-deps worker python scripts/get_weights.py

up: folders  ## start Orthanc and the worker
	$(COMPOSE) up -d

demo: up  ## send a public CT scan and wait for the report
	$(COMPOSE) exec worker python scripts/demo.py

down:  ## stop both; the scans stay in the Docker volume
	$(COMPOSE) down

test:
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -q
