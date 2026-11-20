.PHONY: install test run smoke clean

install:
	python -m pip install -e "[dev]"

test:
	pytest -q

run:
	expiry-lab --claims 5000 --seeds 10 --output outputs/default

smoke:
	expiry-lab --claims 1000 --seeds 2 --scenarios baseline --skip-retention-sensitivity --output outputs/smoke

clean:
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info src/*.egg-info
