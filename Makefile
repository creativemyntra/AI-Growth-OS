.PHONY: setup verify-foundation test

setup:
	bash .devcontainer/post-create.sh

verify-foundation:
	bash scripts/verify-foundation.sh

test:
	@if [ -d tests/dispatcher ]; then \
		python3 -m unittest discover -s tests/dispatcher -v; \
	fi
	@if [ -d services/api/tests ]; then \
		python3 -m pytest services/api/tests -v; \
	fi
	@if [ -f apps/web/package.json ]; then \
		echo "Web application test command will be added with apps/web scaffolding."; \
	fi
