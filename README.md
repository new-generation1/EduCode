# EduCode MVP

MVP веб-платформы для обучения программированию по ТЗ из файла `EduCode — 1 курс (MVP)`.

Стек:

- FastAPI
- SQLite
- Jinja2 templates
- bcrypt для хеширования паролей
- cookie-сессия

## Что реализовано

- регистрация и логин пользователей
- хранение сессии в `HttpOnly` cookie
- список задач и просмотр отдельной задачи
- добавление новых задач
- отправка решений по задачам
- страница `Мои решения`
- peer-review: просмотр чужих решений, комментарии, оценки и рейтинг пользователей
- SQLite база с внешними ключами и параметризованными запросами

## Структура

```text
app/
  auth.py
  config.py
  db.py
  main.py
  static/styles.css
  templates/
```

## Запуск

1. Создайте виртуальное окружение:

```bash
python3 -m venv .venv
```

2. Установите зависимости:

```bash
./.venv/bin/pip install -r requirements.txt
```

3. Запустите приложение:

```bash
./.venv/bin/uvicorn app.main:app --reload
```

4. Откройте в браузере:

```text
http://127.0.0.1:8000
```

## Переменные окружения

- `EDUCODE_SESSION_SECRET`:
  строка для подписи cookie-сессии. Для локального MVP можно не задавать, но для реального деплоя лучше обязательно переопределить.
- `EDUCODE_DATABASE_PATH`:
  путь к файлу SQLite. Для публичного хостинга лучше указывать путь на постоянный диск, например `/var/data/educode.db`.
- `EDUCODE_SESSION_COOKIE_SECURE`:
  значение `true` включает secure-cookie для HTTPS. Для публичного сайта это рекомендуется.

## Основные маршруты

- `GET /health`
- `GET /register`
- `POST /register`
- `GET /login`
- `POST /login`
- `GET /tasks`
- `GET /tasks/{id}`
- `GET /tasks/new`
- `POST /tasks`
- `GET /tasks/{id}/submissions`
- `GET /submissions/{id}`
- `POST /submit`
- `POST /review`
- `GET /my-submissions`
- `GET /ratings`

## База данных

При первом запуске приложение автоматически создаёт файл `educode.db` и таблицы:

- `users`
- `tasks`
- `submissions`
- `reviews`

## Проверка готовности по ТЗ

- регистрация и логин: есть
- работа с задачами: есть
- отправка решений: есть
- peer-review решений: есть
- данные сохраняются в SQLite: есть
- интерфейс для использования без прямой работы с API: есть

## Как сделать сайт общедоступным

Самый простой вариант для текущего проекта на 20 марта 2026 года: `Render`.

Почему:

- у Render есть официальный гайд по FastAPI
- сайт получает публичный URL вида `*.onrender.com`
- для SQLite можно подключить `Persistent Disk`, иначе база будет теряться после перезапуска

Что уже подготовлено в этом проекте:

- добавлен `render.yaml`
- путь к SQLite вынесен в `EDUCODE_DATABASE_PATH`
- для HTTPS можно включить secure-cookie через `EDUCODE_SESSION_COOKIE_SECURE=true`

Шаги деплоя на Render:

1. Загрузите проект в GitHub.
2. В Render создайте `Blueprint` или `Web Service` из репозитория.
3. Если используете `render.yaml`, Render сам подхватит настройки сервиса.
4. Убедитесь, что сервису подключён постоянный диск.
5. После деплоя откройте публичный URL Render.

Официальные источники:

- Render FastAPI docs: https://render.com/docs/deploy-fastapi
- Render Persistent Disks: https://render.com/docs/disks

Важно:

- текущая версия с SQLite подходит для MVP и одного инстанса
- для настоящей многопользовательской нагрузки лучше потом перейти на Postgres
