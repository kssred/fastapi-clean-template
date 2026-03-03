# Server
.PHONY: runserver
runserver:
	uv run uvicorn src.main:app --host localhost --reload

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

# Tests
.PHONY: test
test:
	uv run pytest -s

.PHONY: many_test
many_test:
	for x in {1..5}; do uv run pytest -s; done

.PHONY: cg
cg:
	uv run coverage run -m pytest -s

.PHONY: cg_report
cg_report:
	uv run coverage html
