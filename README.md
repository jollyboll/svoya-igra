# Игровая площадка — Cloud.ru VM

Единый сайт на одной виртуальной машине:
- `/` — приветственная страница и каталог игр;
- `/svoya/` — «Своя Игра»;
- `/health` — проверка сервера;
- `/api/*` и `/ws/*` — API и WebSocket игры.

Новые игры можно добавлять отдельными маршрутами и карточками в `portal.html`.

## Развёртывание на Cloud.ru (Ubuntu 22.04/24.04)

### 1. Подготовить VM

В панели Cloud.ru откройте входящий TCP-порт `8000` в настройках сети/группы безопасности. Для первого теста можно временно разрешить `0.0.0.0/0`. Установите зависимости:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip unzip
```

### 2. Загрузить проект

Скопируйте ZIP на VM, например через `scp`, затем:

```bash
unzip svoya-igra-cloudru-portal.zip
cd svoya-igra
```

### 3. Установить и запустить

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
GAME_BASE_URL="http://ВАШ_ПУБЛИЧНЫЙ_IP:8000" uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Откройте `http://ВАШ_ПУБЛИЧНЫЙ_IP:8000/`. Должна появиться главная страница. Перейдите в «Свою Игру», создайте комнату и проверьте QR-код со второго устройства. Ссылка приглашения должна иметь вид `http://ВАШ_ПУБЛИЧНЫЙ_IP:8000/svoya/?room=1234`.

Остановить сервер: `Ctrl+C`.

### 4. Автозапуск через systemd (необязательно)

Если проект расположен в `/home/ubuntu/svoya-igra`, создайте службу. Если имя пользователя или путь другие — замените их в конфигурации:

```bash
sudo tee /etc/systemd/system/svoya-igra.service > /dev/null <<'SERVICE'
[Unit]
Description=Svoya Igra FastAPI server
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/svoya-igra
Environment=GAME_BASE_URL=http://ВАШ_ПУБЛИЧНЫЙ_IP:8000
ExecStart=/home/ubuntu/svoya-igra/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
SERVICE
sudo systemctl daemon-reload
sudo systemctl enable --now svoya-igra
sudo systemctl status svoya-igra
```

Журнал службы: `sudo journalctl -u svoya-igra -f`.

## Проверка

- `http://ВАШ_ПУБЛИЧНЫЙ_IP:8000/` — главная;
- `http://ВАШ_ПУБЛИЧНЫЙ_IP:8000/health` — JSON с `ok: true`;
- `http://ВАШ_ПУБЛИЧНЫЙ_IP:8000/svoya/` — непосредственно игра.

## Важные замечания

- GitHub Pages и Cloudflare Tunnel больше не нужны. Страница, API и WebSocket используют один origin.
- Сейчас используется HTTP по IP. Для постоянной публичной эксплуатации рекомендуется подключить домен и HTTPS через Nginx + Let's Encrypt; затем поменять `GAME_BASE_URL` на `https://ваш-домен` и перезапустить службу.
- Комнаты хранятся в RAM. Перезапуск процесса удаляет текущие партии.
- Используйте один worker Uvicorn (`--workers 1`): несколько процессов не разделяют состояние комнат в памяти.
- Не публикуйте административные токены и не используйте эту тестовую версию для конфиденциальных данных.

## Добавление следующей игры

Добавьте отдельный маршрут FastAPI (например, `/quiz2/`) и страницу/ресурсы новой игры. Затем добавьте карточку в блок `.games` файла `portal.html`. «Своя Игра» продолжит работать по адресу `/svoya/`.
