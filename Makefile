# Self-verification entrypoint. Mirrors AGENTS.md and CI.
# The local virtualenv lives in .venv (see AGENTS.md for how to create it).

PYTHON ?= .venv/bin/python
RUFF ?= .venv/bin/ruff
APP ?=
FILES ?= .

# Django settings need a secret when no .env is present. If .env exists it is
# the source of truth: python-dotenv loads it and does not override real env
# vars, so exporting defaults here would shadow it. A caller-provided variable
# always wins (the ?= assignments below).
ifeq (,$(wildcard .env))
export SECRET_KEY ?= dev-only-secret-key-not-for-production
export DEBUG ?= True
endif

.PHONY: check migrate-check test test-app coverage lint fmt schema schema-check \
	frontend-lint frontend-names frontend-types frontend-build frontend-check e2e verify \
	line-guard precommit-install

check:  ## Django system checks
	$(PYTHON) manage.py check

migrate-check:  ## Fail when models and migrations have drifted
	$(PYTHON) manage.py makemigrations --check --dry-run

test:  ## Full backend test suite
	$(PYTHON) manage.py test

test-app:  ## One app or test label: make test-app APP=payment
	@test -n "$(APP)" || { echo "usage: make test-app APP=<django app or test label>"; exit 1; }
	$(PYTHON) manage.py test $(APP)

coverage:  ## Full suite with the coverage ratchet (fails under the baseline)
	$(PYTHON) -m coverage run manage.py test
	$(PYTHON) -m coverage report

lint:  ## Python lint (ruff)
	$(RUFF) check .

fmt:  ## Auto-fix and format Python (pass FILES=<path> to limit)
	$(RUFF) check --fix $(FILES)
	$(RUFF) format $(FILES)

schema:  ## Regenerate the OpenAPI schema (docs/openapi.yaml)
	$(PYTHON) manage.py spectacular --file docs/openapi.yaml --validate

schema-check:  ## Fail when docs/openapi.yaml is stale
	$(PYTHON) manage.py spectacular --file docs/openapi.yaml --validate
	git diff --exit-code -- docs/openapi.yaml

frontend-lint:
	cd frontend && NEXT_PUBLIC_API_BASE_URL=$${NEXT_PUBLIC_API_BASE_URL:-http://127.0.0.1:8000} npm run lint

frontend-names:
	cd frontend && npm run check:filenames

frontend-types:
	# next-env.d.ts is generated and gitignored (Next 16 guidance), so a fresh
	# checkout must generate it (and the route types) before type-checking.
	cd frontend && npx next typegen && npx tsc --noEmit

frontend-build:
	cd frontend && NEXT_PUBLIC_API_BASE_URL=$${NEXT_PUBLIC_API_BASE_URL:-http://127.0.0.1:8000} npm run build

frontend-check: frontend-lint frontend-names frontend-types frontend-build  ## Frontend lint + names + types + build

# Playwright starts the Django API (throwaway DB under /tmp) and the Next dev
# server itself. Install the browser once with:
#   cd frontend && npx playwright install chromium
# Override E2E_API_PORT/E2E_WEB_PORT when 8000/3100 are already in use.
e2e:
	cd frontend && E2E_API_PORT=$${E2E_API_PORT:-8000} E2E_WEB_PORT=$${E2E_WEB_PORT:-3100} npx playwright test

line-guard:  ## Full-tree audit of the line limits (500/file, see docs/line-limits.md)
	$(PYTHON) scripts/check_line_limits.py --all

precommit-install:  ## Install pre-commit and enable the git hooks (needs network once)
	$(PYTHON) -m pip install pre-commit
	$(PYTHON) -m pre_commit install

verify: check migrate-check lint schema-check line-guard test frontend-check  ## Everything CI runs
