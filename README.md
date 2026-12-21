# FastAPI Clean Template

Шаблон асинхронного API на FastAPI с готовой регистрацией, входом по email, подтверждением почты и восстановлением пароля. Пользователи и сессии хранятся в PostgreSQL. Redis используется для кеша и очереди Celery. Обработчики HTTP, бизнес-логика и доступ к данным разделены на примере работы с учётной записью.

## Локальный запуск

Понадобятся Python 3.14 (в проекте закреплён 3.14.11), uv, Make, PostgreSQL 18 и Redis. Для `python-magic` нужна системная библиотека `libmagic`. Запустите PostgreSQL и Redis и создайте пустую базу данных. Пользователю базы потребуются права на создание таблиц и индексов.

Из корня проекта установите зависимости и создайте локальный файл настроек:

```sh
uv sync --locked
cp -n .template.env .env
```

Заполните `.env` перед первой миграцией. Приложение и Alembic загружают одну конфигурацию.

| Переменные | Значение для локального запуска |
| --- | --- |
| `ENV_STATE` | `DEVELOP` включает настройки разработки и вывод писем в консоль. |
| `PROTOCOL`, `DOMAIN` | Для локального адреса укажите `http` и `localhost:8000`. |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME`, `DB_PASSWORD` | Адрес PostgreSQL, имя созданной базы и данные пользователя. |
| `REDIS_HOST`, `REDIS_PORT` | По умолчанию `localhost` и `6379`. Кеш использует `REDIS_CACHE_DB` (по умолчанию 4), Celery использует базу 1. |
| `AUTH_SECRET`, `AUTH_TOKEN_ENCRYPTION_KEY` | Два независимых секрета. Для каждого отдельно выполните `uv run python -c "import secrets; print(secrets.token_hex(32))"` и вставьте результат. Для ключа шифрования обязательны 64 шестнадцатеричных символа. |
| `TG_LOGGER_GROUP_ID` | Целое число. Для локального запуска без отправки уведомлений можно указать `0`. Пустое значение из шаблона вызовет ошибку валидации. |
| `TG_LOGGER_REMOTE_URL`, `TG_LOGGER_REMOTE_API_TOKEN` | Адрес и токен внешнего сервиса Telegram-логирования. Для локального запуска поля можно оставить пустыми. |

Примените миграции и запустите API:

```sh
make migrate
make runserver
```

При старте приложение проверяет подключения к PostgreSQL и Redis. Откройте [Swagger UI](http://localhost:8000/docs) или [схему OpenAPI](http://localhost:8000/openapi.json). Swagger UI загружает JavaScript и CSS из каталога `staticfiles/`. В режиме `PRODUCTION` маршрут `/docs` отключён.

Для обработки писем запустите в отдельном терминале `make celery_worker`. В режиме `DEVELOP` ссылку для подтверждения почты или сброса пароля ищите в выводе воркера. Для SMTP в режиме `PRODUCTION` явно задайте `SMTP_BACKEND=src.service.mail.EmailSMTPBackend` и параметры подключения `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`. Путь к почтовому бэкенду по умолчанию в production-конфигурации указывает на отсутствующий модуль.

## Запуск через Docker Compose

Compose запускает API, Celery worker и Celery beat из одного образа. PostgreSQL и Redis запускаются отдельно. Контейнеры используют сеть хоста (`network_mode: host`), поэтому в Linux для служб на той же машине подходят `DB_HOST=localhost` и `REDIS_HOST=localhost`. При использовании Docker Desktop включите поддержку host networking.

Заполните `.env` по таблице выше и для локального запуска через Compose укажите `DOMAIN=localhost:60800`. Compose передаёт переменные контейнерам при запуске. Выполните из корня проекта:

```sh
docker compose build api
docker compose run --rm api alembic upgrade head
docker compose up -d
```

В режиме `DEVELOP` откройте [Swagger UI](http://localhost:60800/docs). Для примера запросов ниже используйте `api=http://localhost:60800`. Команда `docker compose logs -f api celery_worker` показывает вывод API и воркера, а `docker compose down` останавливает сервисы.

## Первый запрос

Зарегистрируйте локального пользователя, войдите и запросите его профиль. Регистрация принимает JSON, а вход — данные формы OAuth2 с email в поле `username`. После успешного входа сервер возвращает `204 No Content` и устанавливает cookie сессии.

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

Для сброса пароля действует только ссылка из последнего запроса. Она одноразовая и по умолчанию действует 15 минут. Смена пароля из профиля также погашает ссылку. После успешного восстановления пароля все сессии пользователя завершаются.

Оба запроса на отправку письма принимают `frontend_url` — адрес страницы, которую откроет пользователь. Сервис добавляет к нему `?token=…`. Страница извлекает токен из ссылки и передаёт его соответствующему маршруту API.

## Команды разработки

| Команда | Действие |
| --- | --- |
| `make check` | Запускает Ruff с автоисправлением, форматирование Black и проверку типов Pyright |
| `uv run pre-commit install` | Устанавливает Git-хуки проекта |
| `uv run alembic revision --autogenerate -m "описание"` | Создаёт миграцию по изменениям моделей. Проверьте сгенерированный файл перед применением |
| `make migrate` / `make downgrade` | Применяет все миграции / откатывает одну ревизию |
| `make celery_beat` | Раз в минуту ставит в очередь задачу удаления просроченных пользовательских сессий. Для выполнения нужен Celery worker |
