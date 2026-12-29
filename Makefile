# Server
.PHONY: runserver
runserver:
	uv run uvicorn src.main:app --host localhost --reload

# Code style
.PHONY: check
check:
	uv run ruff check ./ --fix && uv run black ./ && uv run pyright ./
.PHONY: black
black:
	uv run black ./

# Alembic
.PHONY: migrate
migrate:
	uv run alembic upgrade head

.PHONY: downgrade
downgrade:
	uv run alembic downgrade -1 

# Taskiq
.PHONY: taskiq_worker
taskiq_worker:
	uv run python -m src.core.taskiq.cli worker src.core.taskiq.worker:broker --ack-type when_saved --no-configure-logging

.PHONY: taskiq_scheduler
taskiq_scheduler:
	uv run python -m src.core.taskiq.cli scheduler src.core.taskiq.scheduler:scheduler --no-configure-logging
