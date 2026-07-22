# Magyar bérszámfejtő API — fejlesztői parancsok

.PHONY: help install run test migrate seed reset format lint

help:
	@echo "  install   - pip install -e .[dev]"
	@echo "  run       - uvicorn fejlesztői módban"
	@echo "  test      - pytest"
	@echo "  migrate   - alembic upgrade head"
	@echo "  seed      - psql-lel a 002 + 003 seed-ek"
	@echo "  reset     - DB drop + create + migrate + seed"
	@echo "  format    - ruff format"
	@echo "  lint      - ruff check + mypy"

install:
	pip install -e ".[dev]"

run:
	uvicorn payroll_api.main:app --reload --host 0.0.0.0 --port 8000

test:
	pytest -v

migrate:
	alembic upgrade head

seed:
	psql $$DATABASE_URL -f ../002_seed_tax_constants.sql
	psql $$DATABASE_URL -f ../003_seed_wage_codes.sql

reset:
	dropdb --if-exists payroll_dev
	createdb payroll_dev
	$(MAKE) migrate
	$(MAKE) seed

format:
	ruff format src tests

lint:
	ruff check src tests
	mypy src
