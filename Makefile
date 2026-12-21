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

# Celery
.PHONY: celery_worker
celery_worker:
	uv run celery -A src.core.celery worker --loglevel=INFO 

.PHONY: celery_beat
celery_beat:
	uv run celery -A src.core.celery beat --loglevel=INFO

.PHONY: celery_flower
celery_flower:
	uv run celery -A src.core.celery flower

