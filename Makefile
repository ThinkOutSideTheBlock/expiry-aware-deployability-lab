.PHONY: install test lint run smoke verify clean

install:
	python -m pip install -e ".[dev]"

test:
	python -m pytest -q

lint:
	ruff check .

run:
	expiry-lab --claims 5000 --seeds 10 --output outputs/default

smoke:
	expiry-lab --claims 1000 --seeds 2 --scenarios baseline --skip-retention-sensitivity --output outputs/smoke

verify:
	python -m compileall -q src scripts
	python -m pytest -q
	ruff check .
	expiry-lab --claims 1000 --seeds 2 --scenarios baseline --skip-retention-sensitivity --output outputs/smoke
	python scripts/validate_v020_spec.py
	python scripts/validate_v030_matched_benchmark.py --historical-git
	python scripts/validate_v040_cancellation_callbacks.py
	python scripts/validate_v040_partial_fulfillment.py
	python scripts/validate_v040_reference_model_mapping.py --output-dir /tmp/expiry-lab-v040-model-mapping
	python scripts/run_v060_evidence_recovery.py
	python scripts/validate_v060_evidence_recovery.py
	python scripts/validate_stage_manifest.py --stage v0.6.0
	python scripts/run_v070_adversarial_matrix.py
	python scripts/validate_v070_adversarial_matrix.py
	python scripts/validate_stage_manifest.py --stage v0.7.0

clean:
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info src/*.egg-info
