.PHONY: setup verify-foundation test

setup:
	bash .devcontainer/post-create.sh

verify-foundation:
	bash scripts/verify-foundation.sh

test:
	@if [ -d tests/dispatcher ]; then \
		python3 -m unittest discover -s tests/dispatcher -v; \
	fi
	@if [ -f services/api/requirements-dev.txt ] || [ -f apps/web/package.json ]; then \
		echo "Application test commands must be defined with the first implementation slice."; \
	else \
		echo "No application test suite exists yet; foundation checks are available via make verify-foundation."; \
	fi
