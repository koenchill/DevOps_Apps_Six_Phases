.DEFAULT_GOAL := help
SHELL := bash

.PHONY: help check lint verify run migrate integration build helm-lint

help: ## List golden-path targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

check: ## 1. Fast local gate: compile, unit tests, bash syntax
	bash scripts/check.sh

lint: ## 2. Ruff lint and security rules
	ruff check app tests

run: ## 3. Start the API on 127.0.0.1:8080 (lab mode)
	python3 -m app.main

migrate: ## 3. Apply the database schema (needs DATABASE_URL or DATABASE_URL_FILE)
	python3 -m app.db

integration: ## 4. Compose stack plus smoke test (needs Docker)
	bash scripts/integration.sh

build: ## 5. Build the container image
	docker build -t ops-status:local --build-arg APP_VERSION=local .

helm-lint: ## 6. Lint and render the chart for lab and prod values
	helm lint deploy/helm/ops-status
	helm lint deploy/helm/ops-status -f deploy/helm/ops-status/values-prod.yaml

verify: ## 7. Full pre-release suite (uses whichever tools are installed)
	bash scripts/verify-all.sh
