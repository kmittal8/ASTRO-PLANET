#!/usr/bin/env bash
# setup_vm.sh — Bootstrap astro-vm (Oracle Linux 8, aarch64)
# Run as: ssh -i ~/.oci/vibe.key opc@<IP> 'bash -s' < scripts/setup_vm.sh
set -euo pipefail

echo "=== [1/7] System update ==="
sudo dnf update -y

echo "=== [2/7] Install Python 3.11 + tools ==="
sudo dnf install -y python3.11 python3.11-pip python3.11-devel \
  gcc gcc-c++ make git curl wget nginx

# Ensure python3 + pip3 point to 3.11
sudo alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1
sudo alternatives --install /usr/bin/pip3 pip3 /usr/bin/pip3.11 1

echo "=== [3/7] Create app user and directory ==="
sudo useradd -r -s /bin/false astro 2>/dev/null || true
sudo mkdir -p /opt/astro/backend
sudo chown -R astro:astro /opt/astro

echo "=== [4/7] Copy backend files ==="
# Expects backend/ directory to be present in current dir (rsync or git clone)
sudo cp backend/*.py /opt/astro/backend/
sudo cp backend/requirements.txt /opt/astro/backend/

echo "=== [5/7] Install Python dependencies ==="
sudo python3.11 -m pip install --upgrade pip -q
sudo python3.11 -m pip install -r /opt/astro/backend/requirements.txt 2>&1

echo "=== [6/7] Create systemd service ==="
sudo tee /etc/systemd/system/astro.service > /dev/null << 'UNIT'
[Unit]
Description=Vedic Astrology FastAPI Service
After=network.target

[Service]
Type=simple
User=astro
WorkingDirectory=/opt/astro/backend
Environment="ANTHROPIC_API_KEY=REPLACE_WITH_YOUR_KEY"
Environment="CORS_ORIGINS=*"
ExecStart=/usr/bin/python3.11 -m uvicorn api:app --host 0.0.0.0 --port 8000 --workers 2
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable astro
sudo systemctl start astro

echo "=== [7/7] Configure nginx reverse proxy ==="
sudo tee /etc/nginx/conf.d/astro.conf > /dev/null << 'NGINX'
server {
    listen 80;
    server_name _;

    # Frontend static files (built React app)
    location / {
        root /opt/astro/frontend;
        try_files $uri $uri/ /index.html;
    }

    # Backend API
    location /api/ {
        proxy_pass http://127.0.0.1:8000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        # Required for SSE streaming
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
    }
}
NGINX

sudo systemctl enable nginx
sudo systemctl restart nginx

# Allow nginx to proxy to localhost (SELinux)
sudo setsebool -P httpd_can_network_connect 1

# Open firewall
sudo firewall-cmd --permanent --add-port=80/tcp
sudo firewall-cmd --permanent --add-port=443/tcp
sudo firewall-cmd --permanent --add-port=8000/tcp
sudo firewall-cmd --reload

echo ""
echo "=== Setup complete! ==="
echo "Set ANTHROPIC_API_KEY in /etc/systemd/system/astro.service then:"
echo "  sudo systemctl daemon-reload && sudo systemctl restart astro"
echo ""
echo "API health check: curl http://$(hostname -I | awk '{print $1}'):8000/health"
