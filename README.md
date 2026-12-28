# Сервис бронирования переговорок

Сотрудники могут найти свободную переговорку, выбрать оборудование и забронировать время. Администратор создаёт комнаты и управляет оборудованием. Каждый пользователь видит только свои брони, включая администратора.

[Контракт API](openapi.yaml) · [Решения по проекту](DECISIONS.md) · [Задание](ЗАДАНИЕ.md)

## Запуск

Нужны Docker с Compose v2.24.4 или новее и Python 3 для генерации локальных секретов. Для работы сервиса достаточно контейнеров.

Из корня репозитория один раз создайте `.env` на основе [.env.example](.env.example). Если файл уже есть, пропустите этот шаг. Команда создаёт два независимых значения и сохраняет их в файл с правами владельца.

```bash
python3 - <<'PY'
from pathlib import Path
from secrets import token_hex
import os

template = Path(".env.example").read_text()
config = template.replace("replace-with-db-password", token_hex(32))
config = config.replace("replace-with-jwt-secret", token_hex(32))
os.umask(0o077)
with open(".env", "x") as file:
    file.write(config)
PY
```

Запустите приложение, PostgreSQL и заглушку календаря.

```bash
docker compose up --build -d --wait
docker compose ps
curl -fsS http://localhost:8000/api/v1/health
```

Ожидаемый ответ — `{"status":"ok"}`. Все три контейнера должны получить статус `healthy`. При старте приложения Alembic выполняет `upgrade head`. На пустой базе миграция [0001](alembic/versions/0001_core.py) создаёт таблицы и пользователей, [0002](alembic/versions/0002_equipment.py) — каталог оборудования и связи с комнатами.

- [Swagger UI](http://localhost:8000/docs) — интерактивная документация.
- [OpenAPI в JSON](http://localhost:8000/openapi.json) — схема запущенного приложения.
- [Заглушка календаря](http://localhost:9000/docs) — локальный сервис рабочих дней.

Проверка версии базы и просмотр журналов

```bash
docker compose exec app alembic current
docker compose logs app
```

Остановить сервис можно командой `docker compose down`. Данные PostgreSQL сохраняются в томе `postgres_data`.

## Вход

Учётные записи для локальной проверки создаёт миграция. Срок действия JWT по умолчанию — 60 минут.

| Логин | Учебный пароль | Роль |
|---|---|---|
| `alice` | `alice-secret` | Сотрудник |
| `bob` | `bob-secret` | Сотрудник |
| `admin` | `admin-secret` | Администратор |

В Swagger вызовите `POST /api/v1/auth/token` с логином и паролем. Скопируйте `access_token` в поле **Authorize**. При вызове через HTTP передайте заголовок `Authorization: Bearer <access_token>`.

## Пример бронирования

Пример для Bash создаёт комнату от имени администратора, назначает проектор и бронирует комнату от имени Alice. Дата вычисляется для ближайшего буднего дня не раньше чем через неделю. Запустите команды в одном сеансе терминала.

```bash
api=http://localhost:8000/api/v1
token() {
  curl -fsS "$api/auth/token" -H 'Content-Type: application/json' \
    -d "{\"username\":\"$1\",\"password\":\"$1-secret\"}" |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])'
}
admin=$(token admin)
alice=$(token alice)

room=$(curl -fsS "$api/resources" -H "Authorization: Bearer $admin" \
  -H 'Content-Type: application/json' -d '{"name":"Утро","capacity":8}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

curl -fsS "$api/resources/$room/equipment" -H "Authorization: Bearer $admin" \
  -H 'Content-Type: application/json' -d '{"equipment_id":1}'

day=$(python3 - <<'PY'
from datetime import datetime, timedelta, timezone
day = datetime.now(timezone(timedelta(hours=3))).date() + timedelta(days=7)
while day.weekday() >= 5:
    day += timedelta(days=1)
print(day)
PY
)
key=$(python3 -c 'import uuid; print(uuid.uuid4())')
body="{\"resource_id\":$room,\"starts_at\":\"${day}T10:00:00+03:00\",\"ends_at\":\"${day}T11:00:00+03:00\"}"
booking=$(curl -fsS "$api/bookings" -H "Authorization: Bearer $alice" \
  -H "Idempotency-Key: $key" -H 'Content-Type: application/json' -d "$body" |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

curl -fsS -X POST "$api/bookings/$booking/confirm" -H "Authorization: Bearer $alice"
```

Результат — бронь в статусе `confirmed`. Для отмены отправьте `POST /api/v1/bookings/{booking_id}/cancel` с токеном владельца.

## Правила и маршруты

Префикс всех маршрутов — `/api/v1`. Только `GET /health` и `POST /auth/token` доступны без токена.

| Операция | Доступ |
|---|---|
| `GET /resources`, `GET /resources/{resource_id}` | Любой пользователь |
| `POST /resources` | Администратор |
| `GET /resources/{resource_id}/availability?date=YYYY-MM-DD` | Любой пользователь |
| `GET /bookings`, `POST /bookings` | Собственные брони |
| `GET /bookings/{booking_id}`, `POST /bookings/{booking_id}/confirm`, `POST /bookings/{booking_id}/cancel` | Владелец |
| `GET /equipment`, `GET /resources/{resource_id}/equipment`, `GET /equipment/{equipment_id}/resources` | Любой пользователь |
| `POST /equipment`, `POST /resources/{resource_id}/equipment`, `DELETE /resources/{resource_id}/equipment/{equipment_id}` | Администратор |

- Бронь начинается в будущем, на границе четверти часа. Длительность — от 15 минут до 8 часов включительно. Указывайте смещение часового пояса. Сервис возвращает начало и конец в московском времени.
- Интервал полуоткрытый. Встреча с 10:00 до 11:00 позволяет забронировать ту же комнату с 11:00. Список доступности показывает свободные интервалы в пределах московских суток.
- Одновременно можно иметь до пяти броней в статусах `pending` и `confirmed`, время окончания которых ещё не наступило. Через 15 минут после создания неподтверждённая бронь подлежит отмене. Фоновая задача проверяет такие брони каждые 5 секунд.
- Для создания нужна уникальная строка UUID в заголовке `Idempotency-Key`. При повторе отправьте тот же ключ и тело. Сервер вернёт исходный ответ `201` и тот же `Location`. Изменение тела при том же ключе вызывает `409 IDEMPOTENCY_MISMATCH`.
- Список броней поддерживает `resource_id`, `status`, `from`, `to` и `sort`. Границы применяются ко времени начала, левая включается, правая исключается. Сортировка по `starts_at` или `created_at`, знак минус задаёт убывание. Для списков комнат и броней по умолчанию `limit=20`, максимум 100, `offset=0`.
- Для поиска активных комнат с проектором используйте `GET /equipment/1/resources?is_active=true`. В начальном каталоге также есть доска, ВКС и телевизор. Повторное назначение возвращает `409 EQUIPMENT_ALREADY_ASSIGNED`.

Ошибки содержат объект `error` с полями `code`, `message`, `details` и `request_id`. Например, пересечение броней даёт `409 SLOT_TAKEN`, чужая бронь — `403 FORBIDDEN`.

## Календарь

В локальной конфигурации `CALENDAR_BASE_URL=http://calendar:9000`. Заглушка считает рабочими понедельник–пятницу. Для внешнего сервиса укажите `https://isdayoff.ru` в `.env` и пересоздайте контейнер приложения командой `docker compose up -d app`.

Сервис проверяет дату начала по Москве. При недоступности календаря применяется правило понедельник–пятница, а в созданной брони появляется `calendar_data_stale: true`. Успешные ответы кэшируются в памяти приложения.

## Тесты

```bash
bash tests/run.sh
```

Сценарий запускает все тесты в отдельном проекте Docker Compose. Рабочая база остаётся доступной. Тестовая база размещается в памяти и очищается между сценариями. Проверки отказа календаря идут первыми, пока кэш пуст. Сеть тестового проекта внутренняя. После прогона сценарий удаляет временные контейнеры, образы и сеть, возвращая код завершения pytest.

Для отдельного запуска приёмочных тестов на свежем экземпляре с пустым кэшем и свободным лимитом учебных пользователей установите зависимости из `requirements-dev.txt` в Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
BASE_URL=http://localhost:8000/api/v1 CALENDAR_STUB_URL=http://localhost:9000 \
  pytest tests/acceptance -v
```

При прямом запуске тесты создают комнаты и отменяют свои брони через HTTP. Для повторяемых проверок используйте `bash tests/run.sh`.

## Структура

- [app/routers](app/routers) — маршруты и HTTP-ответы.
- [app/services](app/services) — бизнес-правила, транзакции, календарь и автоотмена.
- [app/repositories](app/repositories) — запросы к PostgreSQL через SQLAlchemy 2 и asyncpg.
- [app/models](app/models) и [app/schemas](app/schemas) — модели базы и схемы Pydantic.
- [alembic/versions](alembic/versions) — миграции.
- [tests/acceptance](tests/acceptance) — приёмочные сценарии. В [tests](tests) также находятся собственные тесты и сценарий запуска.
