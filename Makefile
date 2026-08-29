.PHONY: test-d0 validate-d0 freeze-d0

PYTHON ?= python3

test-d0:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m pytest -q -p no:cacheprovider tests/test_d0_source_registry.py

validate-d0:
	$(PYTHON) scripts/source_registry.py validate

freeze-d0:
	$(PYTHON) scripts/source_registry.py freeze
