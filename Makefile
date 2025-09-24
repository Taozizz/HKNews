.PHONY: install run lint test help

install:
	bash scripts/setup.sh

run:
	bash scripts/run.sh

lint:
	bash scripts/lint.sh

test:
	bash scripts/test.sh

help:
	@echo "Available targets:"
	@echo "  make install  # create venv and install dependencies"
	@echo "  make run      # execute agent entrypoint"
	@echo "  make lint     # run formatting and lint sweep"
	@echo "  make test     # run pytest suite"
