PY ?= .venv/bin/python

.PHONY: setup backfill train backtest forecast score board export site-dev site-build test lint

setup:
	python3 -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -e ".[dev,live]"
	cd site && npm install

backfill:
	$(PY) -m wxsignals.backfill

train:
	$(PY) -m wxsignals.models.train

backtest:
	$(PY) -m wxsignals.backtest.walkforward

forecast:
	$(PY) -m wxsignals.live.run_forecast

board:
	$(PY) -m wxsignals.multimodel

score:
	$(PY) -m wxsignals.live.score

export:
	$(PY) -m wxsignals.export.site

site-dev:
	cd site && npm run dev

site-build:
	cd site && npm run build

test:
	$(PY) -m pytest -q

lint:
	.venv/bin/ruff check src tests && .venv/bin/mypy src
