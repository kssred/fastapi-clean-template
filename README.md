# FastAPI Clean Template

Шаблон асинхронного API на FastAPI с регистрацией, входом по email, подтверждением почты и восстановлением пароля. На примере учётной записи показано, как разделить HTTP-обработчики, бизнес-логику и доступ к данным. PostgreSQL хранит учётные записи, сессии и запросы сброса пароля. Redis обслуживает очередь Taskiq, результаты задач, репозиторий данных и по умолчанию кеш приложения.

[Подготовка](#подготовка) · [Локальный запуск](#локальный-запуск) · [Docker Compose](#запуск-через-docker-compose) · [Маршруты API](#маршруты-api) · [Redis](#redis) · [Кеширование](#кеширование) · [Taskiq](#taskiq) · [Команды разработки](#команды-разработки)

## Подготовка

Для обоих способов запуска нужны PostgreSQL 18 и Redis 6.2 или новее. Начальная миграция вызывает `uuidv7()`, а воркер использует `XAUTOCLAIM` для повторной обработки неподтверждённых задач. Запустите обе службы и создайте пустую базу PostgreSQL. Пользователю базы потребуются права на создание таблиц и индексов.

Для локального запуска установите Python 3.14 (в проекте закреплён 3.14.11), uv, Make и системную библиотеку `libmagic` для `python-magic`. Для запуска в контейнерах нужны Docker и Compose.

В корне проекта создайте `.env` из [шаблона](.template.env). Приложение, Alembic, воркер и планировщик используют общие настройки.

```sh
cp -n .template.env .env
```

| Переменные | Что указать для разработки |
| --- | --- |
| `ENV_STATE` | `DEVELOP` включает настройки разработки и вывод писем в консоль воркера. |
| `PROTOCOL`, `DOMAIN` | `http` и `localhost:8000` при локальном запуске или `localhost:60800` через Compose. |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME`, `DB_PASSWORD` | Адрес PostgreSQL, имя созданной базы и данные пользователя. |
| `AUTH_SECRET`, `AUTH_TOKEN_ENCRYPTION_KEY` | Два независимых секрета. Для каждого отдельно выполните `python3 -c "import secrets; print(secrets.token_hex(32))"` и вставьте результат. Для ключа шифрования обязательны 64 шестнадцатеричных символа. |
| `TG_LOGGER_GROUP_ID` | Целое число. Для локального запуска без отправки уведомлений можно указать `0`. Пустое значение из шаблона вызовет ошибку валидации. |
| `TG_LOGGER_REMOTE_URL`, `TG_LOGGER_REMOTE_API_TOKEN` | Адрес и токен внешнего сервиса Telegram-логирования. Для локального запуска поля можно оставить пустыми. |

Адрес Redis по умолчанию — `localhost:6379`. Если службы работают на других хостах, проверьте [настройки подключений Redis](#redis) перед запуском.

## Локальный запуск

Из корня проекта установите зависимости, примените миграции и запустите API.

```sh
uv sync --locked
make migrate
make runserver
```

При старте приложение проверяет подключения к PostgreSQL и Redis. Откройте [Swagger UI](http://localhost:8000/docs) или [схему OpenAPI](http://localhost:8000/openapi.json). Swagger UI загружает JavaScript и CSS из каталога `staticfiles/`. В режиме `PRODUCTION` маршрут `/docs` отключён.

Для обработки писем и уведомлений запустите `make taskiq_worker` в отдельном терминале. Для ежеминутной очистки сессий запустите ещё один процесс командой `make taskiq_scheduler`. Достаточно одного планировщика на очередь.

## Запуск через Docker Compose

Compose запускает API, воркер Taskiq и планировщик Taskiq из одного образа. PostgreSQL и Redis запускаются отдельно. Контейнеры используют сеть хоста (`network_mode: host`), поэтому в Linux для служб на той же машине подходят `DB_HOST=localhost` и `REDIS_HOST=localhost`. При использовании Docker Desktop включите поддержку host networking.

Используйте `.env` из раздела подготовки. Примените миграции и запустите все три сервиса из корня проекта.

```sh
docker compose build api
docker compose run --rm api alembic upgrade head
docker compose up -d
```

В режиме `DEVELOP` откройте [Swagger UI](http://localhost:60800/docs). Команда `docker compose logs -f api taskiq_worker` показывает вывод API и воркера, а `docker compose down` останавливает сервисы.

При `CACHE_BACKEND=sqlite` все три контейнера используют том `sqlite_cache`, смонтированный в `/opt/fastapi-clean-template/.cache`. Локальный запуск вне Docker использует отдельный файл в каталоге проекта. Команда `docker compose down` сохраняет том.

## Регистрация, вход и профиль

Регистрация принимает JSON. Для входа отправьте форму OAuth2 с email в поле `username`. После успешного входа сервер возвращает `204 No Content` и устанавливает cookie сессии.

Для Compose замените первую строку на `api=http://localhost:60800`. При повторном запуске примера используйте новый адрес или пропустите регистрацию.

```sh
api=http://localhost:8000
cookies=$(mktemp)

curl -i "$api/auth/register" \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","password":"local-example-passphrase"}'

curl -i -c "$cookies" "$api/auth/login" \
  --data-urlencode 'username=dev@example.com' \
  --data-urlencode 'password=local-example-passphrase'

curl -b "$cookies" "$api/user/profile/me"
rm -f "$cookies"
```

## Маршруты API

| Метод | Путь | Назначение |
| --- | --- | --- |
| POST | `/auth/register` | Создать пользователя |
| POST | `/auth/login` | Открыть сессию |
| GET | `/auth/logout` | Отозвать текущую сессию и удалить её cookie у клиента |
| GET, PATCH | `/user/profile/me` | Получить или обновить профиль текущего пользователя |
| POST | `/user/email/verify` | Запросить письмо для подтверждения адреса текущего пользователя |
| GET | `/user/email/verify` | Подтвердить адрес по query-параметру `token` |
| PUT | `/user/password/change` | Изменить пароль текущего пользователя |
| POST | `/user/password/reset` | Запросить письмо для восстановления пароля |
| PATCH | `/user/password/reset` | Передать `token` в строке запроса и новый `password` в JSON |

### Подтверждение почты и восстановление пароля

В обоих запросах на отправку письма укажите `frontend_url` — адрес страницы, которую откроет пользователь. Для подтверждения почты передайте cookie текущей сессии, для сброса пароля — поле `email` в JSON.

Сервис добавляет или заменяет параметр `token`, сохраняя остальные параметры и фрагмент URL. Например, `/reset?lang=ru#form` превращается в `/reset?lang=ru&token=…#form`. Страница извлекает токен и передаёт его соответствующему маршруту API.

Для сброса пароля действует только ссылка из последнего запроса. Она одноразовая и по умолчанию действует 15 минут. Смена пароля из профиля также погашает ссылку. После успешного восстановления пароля все сессии пользователя завершаются.

Ответ `204` означает, что запрос на отправку принят. Письмо отправляет воркер. Если очередь недоступна или истёк таймаут постановки, API возвращает `503`. При сбросе пароля приложение фиксирует новый запрос в PostgreSQL до обращения к очереди. Предыдущая ссылка уже погашена, поэтому после восстановления очереди запросите письмо ещё раз.

В `DEVELOP` ищите ссылку в выводе воркера. В [настройках PRODUCTION](src/core/config/production.py) по умолчанию выбран SMTP с SSL. Задайте `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` и адрес отправителя `SMTP_FROM_EMAIL`. Для STARTTLS задайте `SMTP_USE_SSL=false` и `SMTP_USE_TLS=true`.

## Redis

По умолчанию все четыре клиента подключаются к одному экземпляру Redis через `REDIS_HOST=localhost` и `REDIS_PORT=6379`. Каждый выбирает свою логическую БД.

| БД | Назначение | Переменная |
| --- | --- | --- |
| `/1` | [Очередь Taskiq](src/core/taskiq/broker.py) на Redis Streams. После подтверждения воркер удаляет сообщение вместе с аргументами. | `TASK_BROKER_DB` |
| `/2` | Результаты выполнения задач по ID, включая ошибки. По умолчанию хранятся 24 часа. | `TASK_RESULT_BACKEND_DB` |
| `/3` | [Кеш приложения](src/service/cache/backend/redis/backend.py) при `CACHE_BACKEND=redis`. | `REDIS_CACHE_DB` |
| `/4` | [RedisRepository](src/utils/repository/redis.py) хранит данные по ключам вида `<base_key>:<key>`. | `REDIS_DATA_DB` |

**Почему БД 4 может быть пустой?** При [старте API](src/events.py) метод `RedisRepository.check_connection()` выполняет `PING`. Эта проверка не создаёт ключей. Данные появятся, когда приложение начнёт записывать их через репозиторий. Пользователи и сессии хранятся в PostgreSQL.

Чтобы вынести очередь или результаты на другой сервер, укажите `TASK_BROKER_URL` или `TASK_RESULT_BACKEND_URL`, например `redis://localhost:6379`. Номер БД всегда задавайте отдельно. Значения с номером в пути (`/1`) или параметрах URL (`?db=1`) вызовут ошибку валидации при запуске.

## Кеширование

В [руководстве по кешированию](docs/cache.md) показано, как кешировать асинхронные функции, сбрасывать группы после `commit()` и управлять вложенными вызовами через `Cache-Control`. Кеширование подключается явно через `@cache.cached(...)` или методы `cache`. По умолчанию маршруты шаблона не кешируют ответы.

Выберите в `.env` общее для API и воркеров значение `CACHE_BACKEND` и перезапустите процессы.

| Значение | Область действия кеша |
| --- | --- |
| `redis` (по умолчанию) | Процессы и серверы, подключённые к одной БД Redis |
| `sqlite` | Процессы на одном хосте с общим файлом SQLite |
| `inmemory` | Один процесс. Инвалидация в воркере не затронет API |

При `CACHE_ENABLED=false` приложение вызывает функции напрямую. При любом выборе кеша Redis остаётся нужен для Taskiq и `RedisRepository`.

## Taskiq

| Процесс | Команда | Что делает |
| --- | --- | --- |
| [Воркер](src/core/taskiq/worker.py) | `make taskiq_worker` | Отправляет письма и уведомления Telegram, удаляет истёкшие сессии. |
| [Планировщик](src/core/taskiq/scheduler.py) | `make taskiq_scheduler` | Каждую минуту ставит в очередь задачу `delete-expired-sessions`. |

Параметр `TASK_ENQUEUE_TIMEOUT` ограничивает ожидание постановки задачи в очередь (по умолчанию 3 секунды). Воркер запускает синхронную отправку писем в отдельном потоке. При временной ошибке SMTP или Telegram он повторяет отправку через 2 и 4 секунды.

### Как прочитать результат по ID

В асинхронном коде приложения поставьте задачу в очередь и проверьте результат по её ID.

```python
from src.service.tasks import taskiq_task_service
from src.tasks import send_mail

task_id = await taskiq_task_service.create_task(
    send_mail, subject="Проверка", body="Тестовое письмо", recipients=["dev@example.com"]
)
task = await taskiq_task_service.get_task(task_id)
if await task.is_ready():
    result = await task.get_result()
    print(result.error if result.is_err else result.return_value)
```

Если `is_ready()` вернул `False`, повторите проверку позже с тем же ID. По умолчанию результат доступен 24 часа после записи (`TASK_RESULT_TTL=86400` секунд). После истечения этого срока `is_ready()` тоже вернёт `False`.

[Очистка сессий](src/tasks/sessions.py) возвращает словарь с числом удалённых записей. Например, если воркер удалил пять сессий, в БД результатов Redis у задачи появится такое значение поля `return_value`.

```json
{"return_value": {"expired_count": 5}}
```

### Как добавить задачу

1. Объявите функцию с декоратором `@broker.task`. Импортируйте `broker` из `src.core.taskiq`.
2. Импортируйте задачу в [worker.py](src/core/taskiq/worker.py), добавьте её в `__all__` и перезапустите воркер.
3. Для периодического запуска добавьте `ScheduledTask` в `ProjectScheduleSource.get_schedules()` в [scheduler.py](src/core/taskiq/scheduler.py). Укажите зарегистрированное имя задачи в `task_name` и перезапустите планировщик.

Для каждого потока используйте одну группу потребителей. Воркер удаляет запись из потока при подтверждении. Если процесс остановится до подтверждения, другой воркер может выполнить ту же задачу повторно.

## Команды разработки

| Команда | Действие |
| --- | --- |
| `uv run python -m unittest discover -s tests` | Запускает тесты. Для проверок Redis нужен `redis-server` в `PATH`. Тесты запускают временный экземпляр через Unix-сокет |
| `uv run python -m unittest discover -s tests -k SQLite` | Проверяет SQLiteBackend и CacheService на временных файлах SQLite |
| `make check` | Запускает Ruff с автоисправлением, форматирование Black и проверку типов Pyright |
| `uv run pre-commit install` | Устанавливает Git-хуки проекта |
| `uv run alembic revision --autogenerate -m "описание"` | Создаёт миграцию по изменениям моделей. Проверьте сгенерированный файл перед применением |
| `make migrate` / `make downgrade` | Применяет все миграции / откатывает одну ревизию |
