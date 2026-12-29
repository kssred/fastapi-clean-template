"""Запуск CLI Taskiq с настройками логирования проекта"""

import sys
from logging.config import dictConfig

from taskiq.__main__ import main

from src.logs.config import LOG_CONFIG, TASKIQ_LOG_LEVEL

# При spawn и forkserver дочерний процесс загружает точку входа как __mp_main__.
if __name__ in {"__main__", "__mp_main__"}:
    dictConfig(LOG_CONFIG)

if __name__ == "__main__":
    # Taskiq выставляет уровень логгера даже с --no-configure-logging.
    sys.argv.extend(["--log-level", TASKIQ_LOG_LEVEL])
    main()
