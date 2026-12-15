PY      ?= python3
VENV    ?= .venv
BIN      = $(VENV)/bin
PORT    ?= 8000

.PHONY: setup run test lint format bench fixture docker clean

setup: ## venv + deps + database + stations (offline, ~10 s)
	test -d $(VENV) || $(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -r requirements-dev.txt
	$(BIN)/python manage.py migrate --noinput
	$(BIN)/python manage.py loaddata stations

run: ## dev server on $(PORT)
	$(BIN)/python manage.py runserver 0.0.0.0:$(PORT)

test: ## lint + tests with coverage
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .
	$(BIN)/pytest --cov --cov-report=term --cov-fail-under=90

lint:
	$(BIN)/ruff check .

format:
	$(BIN)/ruff format .
	$(BIN)/ruff check . --fix

bench: ## time 10 sample routes (needs network for the cold runs)
	$(BIN)/python scripts/benchmark.py

fixture: ## re-run the CSV pipeline and refresh the committed fixture
	$(BIN)/python manage.py load_stations data/fuel-prices-for-be-assessment.csv
	$(BIN)/python manage.py dumpdata stations.FuelStation --output stations/fixtures/stations.json

docker:
	docker compose up --build

clean:
	rm -rf $(VENV) db.sqlite3 .pytest_cache .ruff_cache .coverage htmlcov
