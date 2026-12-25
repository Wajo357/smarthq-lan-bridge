
#!/usr/bin/env bash

set -e

APP_DIR="$HOME/smarthq-lan-bridge-service"

mkdir -p "$APP_DIR"

cd "$APP_DIR"



REPO_RAW="https://githubusercontent.com"

curl -fsSL "$REPO_RAW/ge_bridge.py" -o ge_bridge.py

curl -fsSL "$REPO_RAW/web_setup.py" -o web_setup.py



python3 -m venv venv

./venv/bin/pip install --upgrade pip

PY_VER=$(./venv/bin/python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')

if [ "$PY_VER" = "3.7" ]; then

  ./venv/bin/pip install "gehomesdk==0.5.41" flask aiohttp lxml

else

  ./venv/bin/pip install gehomesdk flask aiohttp lxml

fi



sudo tee /etc/systemd/system/ge-bridge.service > /dev/null << SVC

[Unit]

Description=Unofficial LAN Bridge for GE SmartHQ

After=network-online.target

Wants=network-online.target



[Service]

User=$USER

WorkingDirectory=$APP_DIR

ExecStart=$APP_DIR/venv/bin/python $APP_DIR/ge_bridge.py

Restart=always

RestartSec=10



[Install]

WantedBy=multi-user.target

SVC



sudo systemctl daemon-reload

sudo systemctl enable ge-bridge.service

sudo systemctl restart ge-bridge.service

echo "Installed! Open http://$(hostname -I | awk '{print $1}'):5055 in your browser to sign in."

