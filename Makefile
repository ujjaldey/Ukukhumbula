UV ?= uv
SHELL := /bin/bash

.DEFAULT_GOAL := help
.PHONY: help install install-deps doctor test lint format package run run-local run-remote script python debug debug-script deploy logs status restart stop service-install

help: ## List available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Create/refresh the local dev environment (macOS/Linux)
	$(UV) sync --extra dev

install-deps: ## Sync to the Pi and install the e-Paper system + Python dependencies there
	./scripts/deploy.sh
	./scripts/remote.sh install-deps

doctor: ## Check local tools, deploy.conf, SSH access, Pi Python and e-Paper dependencies
	./scripts/doctor.sh

test: ## Run the test suite locally (no Pi needed)
	$(UV) run pytest -q

lint: ## Check formatting and lint rules
	$(UV) run ruff check . && $(UV) run ruff format --check .

format: ## Auto-format the code
	$(UV) run ruff format . && $(UV) run ruff check --fix .

package: ## Build the Python wheel and downloadable Raspberry Pi release zip
	./scripts/package_release.sh

run: ## Sync to the Pi and run there: prints "Hello, World!" from the Pi
	./scripts/deploy.sh
	./scripts/remote.sh run $(ARGS)

run-local: ## Run on the Mac with a simulated display (no SPI/GPIO access)
	$(UV) run ukukhumbula --simulate $(ARGS)

run-remote: ## Run the already-deployed code on the Pi (no sync)
	./scripts/remote.sh run $(ARGS)

python: ## Run the Pi's Python directly, e.g. make python ARGS="--version"
	./scripts/remote.sh python $(ARGS)

script: ## Run a project .py file on the Pi, e.g. make script ARGS="path/to/script.py"
	./scripts/remote.sh script $(ARGS)

debug: ## Sync, start the app under debugpy on the Pi, wait for "Attach to Pi"
	./scripts/deploy.sh
	./scripts/remote.sh debug $(ARGS)

debug-script: ## Same as `debug`, for a .py file in this project (ARGS="path.py --flag")
	./scripts/deploy.sh
	./scripts/remote.sh debug-script $(ARGS)

deploy: ## Sync code to the Pi over SSH and prepare its virtualenv
	./scripts/deploy.sh

logs: ## Follow the systemd service logs on the Pi
	./scripts/remote.sh logs

status: ## Show the systemd service status on the Pi
	./scripts/remote.sh status

restart: ## Restart the systemd service on the Pi
	./scripts/remote.sh restart

stop: ## Stop the systemd service on the Pi
	./scripts/remote.sh stop

service-install: ## Sync to the Pi, then install/update the systemd unit and (re)start it
	./scripts/deploy.sh
	./scripts/remote.sh service-install
