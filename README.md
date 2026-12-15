# HLRA — Home Local Remote Access

HLRA — веб-менеджер удалённых подключений по протоколам **SSH**, **RDP** и **VNC**.  
Единый интерфейс в браузере: список подключений, авторизация пользователей, запуск сессии в один клик, полноэкранный режим и передача клавиатурных сочетаний в удалённую сессию.

> Название: **HLRA** (Home Local Remote Access)

## Возможности

- **Протоколы:** SSH, RDP, VNC.
- **Web UI:** современный адаптивный интерфейс, работает в браузере.
- **Авторизация:** вход по логину/паролю, сессии на cookie, пароли хэшируются (bcrypt).
- **Хранилище:** SQLite (по умолчанию локальный файл), пароли подключений шифруются (Fernet, ключ выводится из `HLRA_SECRET_KEY`).
- **SSH:** интерактивный терминал в браузере на базе xterm.js + WebSocket-мост к SSH (Paramiko).
- **VNC:** подключение через noVNC (WebSocket-прокси к VNC-серверу).
- **RDP:** подключение через Guacamole (`guacd`) с веб-клиентом (Guacamole Common JS). В `docker-compose` сервис `guacd` уже подключён.
- **Полноэкранный режим:** кнопка в интерфейсе и клавиша `F11` на странице сессии.
- **Передача сочетаний клавиш:** клавиатура захватывается активной сессией (xterm / Guacamole / noVNC), включая `Ctrl`, `Alt`, `Tab`, функциональные клавиши и др.
- **Docker / Docker Compose:** готовые файлы для запуска.

## Скриншоты (описание)

- Экран входа / первичной настройки администратора.
- Дашборд с карточками подключений (SSH/RDP/VNC).
- Страница SSH-терминала.
- Страница RDP/VNC сессии с полноэкранным режимом.

## Запуск через Docker Compose с образом из Docker Hub

Требования: Docker и Docker Compose. Файл `docker-compose.yml` самодостаточен: `.env` для него не нужен, все переменные заданы прямо в файле.

### 1. Подготовьте compose-файл

```bash
git clone <your-repo-url> hlra
cd hlra
# откройте docker-compose.yml и отредактируйте три значения:
#   image: your-dockerhub-username/hlra:latest  -> ваш логин Docker Hub
#   HLRA_SECRET_KEY: change-me-to-a-long-random-secret -> длинная случайная строка
#   HLRA_ADMIN_PASSWORD: admin -> свой пароль администратора
```

Если образ приватный, перед запуском выполните `docker login`.

```yml
services:
  hlra:
    image: artyvr/hlra:latest
    container_name: hlra
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      HLRA_SECRET_KEY: change-me-to-a-long-random-secret
      HLRA_DATABASE_URL: sqlite+aiosqlite:////app/data/hlra.db
      HLRA_ADMIN_USERNAME: admin
      HLRA_ADMIN_PASSWORD: admin
      HLRA_GUACD_HOST: guacd
      HLRA_GUACD_PORT: "4822"
      HLRA_SECURE_COOKIES: "false"
    volumes:
      - hlra_data:/app/data
    depends_on:
      - guacd
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s

  guacd:
    image: guacamole/guacd:1.5.5
    container_name: hlra-guacd
    restart: unless-stopped

volumes:
  hlra_data:

```

### 2. Запустите

```bash
docker compose -f docker-compose.yml up -d
```

Compose скачает образ HLRA и `guacamole/guacd:1.5.5` (нужен для RDP) и поднимет оба сервиса.

### 3. Проверьте работу

```bash
docker compose ps
docker compose logs -f hlra
curl http://localhost:8000/healthz
```

После запуска откройте [http://localhost:8000](http://localhost:8000) и войдите под заданными логином/паролем администратора.

### 4. Обновление и остановка

```bash
docker compose pull                 # скачать свежий образ
docker compose up -d                # пересоздать контейнеры с новым образом
docker compose down                 # остановить, сохранив данные в volume hlra_data
```

Данные SQLite хранятся в volume `hlra_data`, поэтому `docker compose down` без флага `-v` не удаляет базу.

### Альтернатива: `docker run` без `guacd`

Запуск без клонирования репозитория (только веб-приложение, без встроенного `guacd` для RDP):

```bash
docker run -d --name hlra \
  -p 8000:8000 \
  -e HLRA_SECRET_KEY='change-me-to-a-long-random-secret' \
  -e HLRA_ADMIN_USERNAME=admin \
  -e HLRA_ADMIN_PASSWORD=admin \
  -v hlra_data:/app/data \
  <username>/hlra:latest
```

Откройте [http://localhost:8000](http://localhost:8000); RDP в этом варианте работать не будет без отдельного `guacd`.

## Быстрый старт (Docker Compose, сборка из исходников)

```bash
git clone <your-repo-url> hlra
cd hlra
cp .env.example .env
# отредактируйте .env: задайте HLRA_SECRET_KEY и пароль администратора
docker compose -f docker-compose.local.yml up -d --build
```

По умолчанию (если не заданы переменные) будет создан администратор:
- логин: `admin`
- пароль: `admin`

**Сразу смените пароль администратора** (создайте нового пользователя/пересоздайте с другим паролем через переменные окружения при первом запуске) и задайте `HLRA_SECRET_KEY`.

### Что поднимается

- `hlra` — веб-приложение (FastAPI + Uvicorn), порт `8000`.
- `guacd` — backend Apache Guacamole для RDP/VNC по протоколу Guacamole.
- volume `hlra_data` — хранение SQLite базы (`/app/data/hlra.db`).

> Для RDP через Docker Hub-образ используйте `docker compose` с сервисом `guacd` (как в этом репозитории). `docker run` сам по себе поднимет только веб-приложение; SSH и VNC (встроенный proxy) будут работать, RDP — только при доступном `guacd`.

## Локальный запуск (без Docker)

Требования: Python 3.11+, `uv` (или `pip`).

```bash
uv venv
source .venv/bin/activate
uv pip install -e .
cp .env.example .env
# при необходимости отредактируйте .env
mkdir -p data
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Откройте [http://localhost:8000](http://localhost:8000).

> Примечание: RDP в локальном режиме требует запущенный `guacd` и настроенные `HLRA_GUACD_HOST`/`HLRA_GUACD_PORT`.  
> SSH и VNC (через встроенный websocket-прокси) работают без `guacd`.

## Переменные окружения

Значения ниже задаются в `.env` для `docker-compose.local.yml`. В `docker-compose.yml` (Docker Hub) все значения прописаны прямо в файле.

| Переменная | По умолчанию | Описание |
|---|---|---|
| `HLRA_SECRET_KEY` | `change-me...` | Секрет для подписи сессий и шифрования паролей подключений. **Обязательно смените в продакшене.** |
| `HLRA_DATABASE_URL` | `sqlite+aiosqlite:///./data/hlra.db` | URL базы данных SQLite. |
| `HLRA_HOST` | `0.0.0.0` | Адрес бинда. |
| `HLRA_PORT` | `8000` | Порт приложения. |
| `HLRA_ADMIN_USERNAME` | `admin` | Логин администратора, создаётся при первом запуске (если пользователей нет). |
| `HLRA_ADMIN_PASSWORD` | `admin` | Пароль администратора при первом запуске. |
| `HLRA_GUACD_HOST` | пусто | Хост `guacd` (для RDP/Guacamole). В compose — `guacd`. |
| `HLRA_GUACD_PORT` | `4822` | Порт `guacd`. |
| `HLRA_SECURE_COOKIES` | `false` | Включите `true` при работе за HTTPS. |

## Архитектура

```text
Browser (Web UI)
  ├── /login, /            -> FastAPI + Jinja2 (HTML)
  ├── /api/connections     -> CRUD подключений (REST + form)
  ├── /ws/ssh/{id}         -> WebSocket <-> SSH (Paramiko)
  ├── /ws/vnc/{id}         -> WebSocket <-> TCP прокси к VNC-серверу (noVNC)
  └── /ws/guac/{id}        -> WebSocket <-> guacd (Guacamole protocol) для RDP/VNC

Storage: SQLite (users, connections; passwords encrypted)
```

### Стек

- **Backend:** Python, FastAPI, SQLAlchemy (async) + aiosqlite, Jinja2
- **Auth:** подписанные cookie-сессии (itsdangerous), bcrypt (passlib)
- **SSH:** Paramiko + WebSocket bridge
- **RDP/VNC:** Apache Guacamole `guacd` + Guacamole Common JS (frontend)
- **VNC (fallback):** встроенный WebSocket-TCP bridge + noVNC (пароль берётся из сохранённого подключения через защищённый API)
- **Frontend:** Vanilla JS, xterm.js, noVNC, Guacamole Common JS, кастомный CSS

## Безопасность (важно)

- Задайте уникальный длинный `HLRA_SECRET_KEY`.
- Смените пароль администратора по умолчанию.
- Запускайте за HTTPS (reverse proxy: Nginx/Caddy/Traefik) и включите `HLRA_SECURE_COOKIES=true`.
- Ограничьте доступ к HLRA (VPN/firewall/внутренняя сеть), так как он даёт доступ к удалённым системам.
- Пароли подключений хранятся в БД в зашифрованном виде, но ключ шифрования выводится из `HLRA_SECRET_KEY` — защищайте секрет и файл БД.
- Для production рекомендуется добавить дополнительную защиту (2FA, аудит, лимиты попыток входа, внешнюю БД/секрет-хранилище) в соответствии с вашей моделью угроз.

## Разработка

```bash
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
ruff check .
pytest
```

Структура проекта:

```text
app/
  main.py            # FastAPI app, страницы, bootstrap
  config.py          # настройки из env
  db.py              # SQLAlchemy engine/session
  models.py          # User, Connection
  schemas.py         # pydantic-схемы
  security.py        # хэширование/шифрование/сессии
  deps.py            # зависимости авторизации
  routers/
    auth.py          # login/logout/setup
    connections.py   # CRUD подключений
    terminal.py      # WebSocket endpoints (SSH/VNC/Guacamole)
  services/
    ssh_bridge.py    # SSH <-> WebSocket
    vnc_bridge.py    # VNC TCP <-> WebSocket
    guacamole.py     # guacd <-> WebSocket
static/              # CSS/JS
templates/           # Jinja2 шаблоны
data/                # SQLite (runtime, не коммитится)
```

## Ограничения и заметки

- **RDP**: требует доступный `guacd`. Это стандартный и надёжный способ браузерного RDP; в compose он включён по умолчанию.
- **VNC**: поддерживается через встроенный TCP WebSocket bridge (для noVNC). Для вариантов с Guacamole-протоколом можно расширить клиентскую страницу аналогично RDP.
- **SSH**: терминал интерактивный; для продвинутых сценариев (ключи, jump-hosts, SFTP) архитектуру можно расширить.
- Проект ориентирован на домашнюю/локальную сеть и доверенную среду.

## Лицензия

MIT — см. [LICENSE](LICENSE).
