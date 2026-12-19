# HLRA — Home Local Remote Access

HLRA — веб-менеджер удалённых подключений по протоколам **SSH**, **RDP** и **VNC**.
Единый интерфейс в браузере: список подключений, авторизация пользователей, запуск сессии в один клик,
полноэкранный режим и передача клавиатурных сочетаний в удалённую сессию.

Проект полностью автономен: RDP-бэкенд (FreeRDP), веб-клиенты (noVNC, xterm.js) и шрифты находятся
в одном образе. Не нужны отдельные сервисы и внешние CDN.

## Возможности

- **Протоколы:** SSH, RDP, VNC.
- **Web UI:** современный адаптивный интерфейс в цветовой схеме Monokai Classic (включая тему терминала), работает в браузере без доступа к интернету. Компактные квадратные плитки подключений, выпадающие списки и диалоги (в том числе подтверждение удаления) оформлены единообразно.
- **Авторизация:** вход по логину/паролю, сессии на cookie, пароли хэшируются (bcrypt).
- **Пользователи:** администратор создаёт пользователей (при желании — сразу с подключениями) и сбрасывает их пароли; обычные пользователи видят и меняют только свои подключения.
- **Хранилище:** SQLite, пароли подключений шифруются (Fernet, ключ выводится из `HLRA_SECRET_KEY`).
- **SSH:** интерактивный терминал на базе локально вендорированного xterm.js + WebSocket к Paramiko.
- **RDP:** `xfreerdp3` в виртуальном X-дисплее (Xvfb) + локальный x11vnc + noVNC в браузере.
- **VNC:** встроенный WebSocket→TCP мост + локальный noVNC.
- **Несколько сессий:** рабочая область с вкладками — подключения к разным хостам работают одновременно, переключение не разрывает сессии; при возврате к RDP/VNC-вкладке экран принудительно перерисовывается.
- **Полноэкранный режим:** кнопка и клавиша `F11`.
- **Передача сочетаний клавиш:** `Ctrl+Alt+Del` и клавиатура передаются в активную сессию.
- **Docker / Docker Compose:** готовые файлы для запуска.

## Быстрый старт

### Образ из Docker Hub

```bash
docker compose pull
docker compose up -d
curl http://localhost:8000/healthz
```

Откройте [http://localhost:8000](http://localhost:8000) и войдите под заданными в compose
логином/паролем администратора.

### Сборка из исходников

```bash
cp .env.example .env      # задайте HLRA_SECRET_KEY и пароль администратора
docker compose -f docker-compose.local.yml up -d --build
```

Образ включает `freerdp3-x11`, `xvfb`, `x11vnc` — отдельные контейнеры и сервисы не нужны.

### Установка без Docker (скрипт)

Для Linux есть установочный скрипт: создаёт `.venv`, устанавливает зависимости, готовит `.env`/`data`
и (опционально) ставит системные пакеты для RDP.

```bash
./scripts/install.sh                 # установка в текущем каталоге
./scripts/install.sh --dev           # + зависимости для разработки
sudo ./scripts/install.sh --with-systemd  # + systemd-сервис hlra.service
```

После установки:

```bash
set -a; source .env; set +a
.venv/bin/python -m uvicorn app.main:app --host "${HLRA_HOST:-0.0.0.0}" --port "${HLRA_PORT:-8000}"
```

Полезные опции: `--no-rdp-deps` (не ставить системные пакеты для RDP), `--dir PATH`, `--port PORT`,
`--service-user USER`.

### Локальный запуск (без Docker, вручную)

Требования: Python 3.11+, `uv` (или `pip`), и системные пакеты `freerdp3-x11`, `xvfb`, `x11vnc`
(имена могут отличаться в вашем дистрибутиве).

```bash
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
mkdir -p data
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

SSH и VNC работают без системных зависимостей; для RDP нужны перечисленные бинарники.

## Переменные окружения

| Переменная | По умолчанию | Описание |
|---|---|---|
| `HLRA_SECRET_KEY` | `change-me...` | Секрет подписи сессий и шифрования паролей. Обязательно смените. |
| `HLRA_DATABASE_URL` | `sqlite+aiosqlite:///./data/hlra.db` | URL базы данных. |
| `HLRA_HOST` | `0.0.0.0` | Адрес бинда. |
| `HLRA_PORT` | `8000` | Порт приложения. |
| `HLRA_ADMIN_USERNAME` | `admin` | Логин администратора при первом запуске. |
| `HLRA_ADMIN_PASSWORD` | `admin` | Пароль администратора при первом запуске. |
| `HLRA_RDP_FREERDP_BIN` | `xfreerdp3` | Исполняемый файл FreeRDP. |
| `HLRA_RDP_VNC_BIN` | `x11vnc` | Исполняемый файл VNC-сервера. |
| `HLRA_RDP_XVFB_BIN` | `Xvfb` | Исполняемый файл виртуального X-сервера. |
| `HLRA_RDP_DISPLAY_MIN` | `100` | Первый номер виртуального X-дисплея. |
| `HLRA_RDP_DISPLAY_MAX` | `199` | Последний номер виртуального X-дисплея. |
| `HLRA_RDP_COLOR_DEPTH` | `24` | Глубина цвета RDP-сессии. |
| `HLRA_SECURE_COOKIES` | `false` | `true` при работе за HTTPS. |

## Архитектура

```text
Browser
  ├── /login, /                 -> FastAPI + Jinja2
  ├── /workspace                -> вкладки с несколькими сессиями
  ├── /api/connections          -> CRUD подключений
  ├── /api/users                -> управление пользователями (только admin)
  ├── /ws/ssh/{id}              -> WebSocket <-> SSH (Paramiko)
  ├── /ws/vnc/{id}              -> WebSocket <-> TCP (noVNC)
  └── /ws/rdp/{id}              -> WebSocket <-> x11vnc <-> Xvfb <-> xfreerdp3
```

Стек: Python, FastAPI, SQLAlchemy + aiosqlite, Jinja2, Paramiko, Crypto/Fernet, noVNC, xterm.js.

### RDP без внешних сервисов

Для каждого RDP-подключения создаётся изолированная связка процессов:

1. `Xvfb` поднимает виртуальный X-дисплей нужного разрешения.
2. `xfreerdp3` подключается к удалённому RDP-серверу внутри этого дисплея
   (учётные данные передаются через stdin, а не через argv).
3. `x11vnc` публикует дисплей на локальный TCP-порт.
4. HLRA мостит браузерный WebSocket к этому порту, а noVNC отображает рабочий стол.

Все процессы завершаются при закрытии WebSocket. Максимум сессий ограничен диапазоном
`HLRA_RDP_DISPLAY_MIN..MAX`.

## Безопасность

- Задайте уникальный длинный `HLRA_SECRET_KEY` и смените пароль администратора.
- Запускайте за HTTPS и включите `HLRA_SECURE_COOKIES=true`.
- Ограничьте доступ к HLRA (VPN/firewall), так как он даёт доступ к удалённым машинам.
- Внутренний VNC-порт слушает только `127.0.0.1`; доступ к нему возможен только через
  аутентифицированный WebSocket HLRA.
- SSH по умолчанию автоматически принимает новые host keys (`AutoAddPolicy`). Если подключения
  выходят в недоверенную сеть, проверка отпечатков хоста должна быть включена отдельно.

## Разработка

```bash
uv sync --frozen --extra dev   # установка строго из uv.lock
uv run ruff check .
uv run pytest -q
```

Тесты изолированы: `tests/conftest.py` перед каждым тестом очищает тестовую БД,
поэтому порядок запуска тестов не влияет на результат.

Структура:

```text
app/
  main.py                 # FastAPI, lifespan, bootstrap admin
  config.py               # настройки из env
  db.py / models.py       # SQLAlchemy
  security.py / deps.py   # единая проверка сессии, шифрование
  http_utils.py           # согласование Accept (HTML vs JSON)
  routers/
    pages.py              # HTML-страницы (/ , /login, /users, /connect, /workspace)
    auth.py               # login/logout/setup
    users.py              # управление пользователями (admin)
    connections.py        # CRUD подключений
    terminal.py           # WebSocket-эндпоинты
  services/
    connection_service.py # валидация и создание подключений
    ssh_bridge.py         # SSH <-> WebSocket
    vnc_bridge.py         # WebSocket <-> TCP
    rdp_session.py        # FreeRDP + Xvfb + x11vnc
static/
  css/                    # тема
  js/                     # UI дашборда, рабочей области и SSH-терминала
  vendor/novnc/           # локальный noVNC (MPL-2.0)
  vendor/xterm/           # локальный xterm.js (MIT)
templates/                # Jinja2-шаблоны
```

## Лицензия

MIT — см. [LICENSE](LICENSE). Вендорённые библиотеки сохраняют свои лицензии
(noVNC — MPL-2.0, xterm.js — MIT).
