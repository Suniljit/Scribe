# One place to run Scribe from. Run `make` to list the commands.
# Must work with GNU Make 3.81, the version macOS ships.

.DEFAULT_GOAL := help
.PHONY: help setup app app-dev web install build package check hooks tools

FRONTEND_DEPS := frontend/node_modules/.package-lock.json
ELECTRON_DEPS := electron/node_modules/.package-lock.json
# Electron itself, which its npm package downloads. It writes this file last.
ELECTRON_APP := electron/node_modules/electron/path.txt
FRONTEND_BUILD := frontend/dist/index.html
# Folders are listed too, so that deleting a file also triggers a rebuild.
FRONTEND_SOURCES := $(shell find frontend/src frontend/public) \
	frontend/index.html frontend/vite.config.ts $(wildcard frontend/tsconfig*.json)
# Not `npm run dev`: npm can exit without stopping Vite, which then keeps the port.
VITE := cd frontend && exec node_modules/.bin/vite
# Loads the page from Vite's port in both app commands, because projects and settings
# are stored per address and would seem to vanish when switching between the two.
ELECTRON := cd electron && exec npm run dev

help: ## List the commands
	@awk -F ':.*## ' '/^[a-z-]+:.*## / { printf "  make %-9s %s\n", $$1, $$2 }' Makefile

setup: install backend/.env ## First-time setup: install everything and create backend/.env

app: tools $(FRONTEND_BUILD) $(ELECTRON_APP) ## Run the macOS app
	@sh scripts/run-together.sh "$(VITE) preview --port 5174 --strictPort" "$(ELECTRON)"

app-dev: tools $(FRONTEND_DEPS) $(ELECTRON_APP) ## Run the macOS app, reloading as you edit the front end
	@sh scripts/run-together.sh "$(VITE)" "$(ELECTRON)"

web: tools $(FRONTEND_DEPS) ## Run in the browser, reloading as you edit
	@sh scripts/run-together.sh \
		"cd backend && exec uv run uvicorn app.main:app --reload --port 8001" \
		"$(VITE)"

install: tools $(FRONTEND_DEPS) $(ELECTRON_APP) ## Install or update all dependencies
	cd backend && uv sync

build: tools $(FRONTEND_BUILD) ## Build the front end

package: tools $(FRONTEND_BUILD) $(ELECTRON_DEPS) ## Package the macOS app as a .dmg in electron/dist
	cd electron && npm run dist

check: tools $(FRONTEND_DEPS) $(ELECTRON_DEPS) ## Run every lint, type check and test
	cd backend && uv run ruff check . && uv run ty check . && uv run pytest
	cd frontend && npm run lint && npm run typecheck
	cd electron && npm run lint

hooks: tools ## Install the git hooks
	uv run pre-commit install --hook-type pre-commit --hook-type pre-push

tools:
	@for tool in uv npm ffmpeg; do \
		command -v $$tool >/dev/null || { echo "$$tool is not installed. See Prerequisites in README.md." >&2; exit 1; }; \
	done

backend/.env:
	cp backend/.env.example $@
	@echo "Now set HF_TOKEN in backend/.env. Speaker labels need it."

# npm writes node_modules/.package-lock.json last, so it dates the install.
# `npm ci` keeps package-lock.json untouched, unlike `npm install`.
%/node_modules/.package-lock.json: %/package.json %/package-lock.json
	cd $* && npm ci
	@touch $@

# npm 12 and later skip this download, and a failed one can still exit without an error.
$(ELECTRON_APP): $(ELECTRON_DEPS)
	@test -f $@ || rm -rf electron/node_modules/electron/dist
	node electron/node_modules/electron/install.js
	@test -f $@ || { echo "Electron did not finish installing. Run the command again." >&2; exit 1; }
	@touch $@

$(FRONTEND_BUILD): $(FRONTEND_DEPS) $(FRONTEND_SOURCES)
	cd frontend && npm run build
