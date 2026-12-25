# Rebuilds everything from data/raw: marts -> tests -> executed notebooks -> Postgres -> Metabase.
.PHONY: all install marts test notebooks up load dashboards verify down clean

export PYTHONPATH := $(CURDIR)/src
NOTEBOOKS := $(wildcard notebooks/*.py)

all: marts test notebooks

install:
	pip install -r requirements.txt

marts:
	python -m expkit.marts

test:
	pytest -q

notebooks:
	jupytext --to ipynb $(NOTEBOOKS)
	jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb

# dashboards: needs the compose stack (make up) running
up:
	docker compose up -d

load:
	python scripts/load_postgres.py

dashboards:
	python scripts/setup_metabase.py

verify:
	python scripts/verify_metabase.py

down:
	docker compose down

clean:
	rm -rf data/marts/*
