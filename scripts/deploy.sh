#!/usr/bin/env bash
# deploy.sh — Deploy latest code to astro-vm
# Usage: ./scripts/deploy.sh <VM_IP>
set -euo pipefail

VM_IP="${1:-140.245.195.68}"
SSH_KEY="${HOME}/.oci/vibe.key"
REMOTE="opc@${VM_IP}"

echo "=== Deploying to ${VM_IP} ==="

# 1. Sync backend files
echo "→ Syncing backend..."
rsync -avz --delete -e "ssh -i ${SSH_KEY} -o StrictHostKeyChecking=no" \
  backend/ "${REMOTE}:/tmp/astro-backend/"

ssh -i "${SSH_KEY}" "${REMOTE}" "
  sudo cp /tmp/astro-backend/*.py /opt/astro/backend/
  sudo cp /tmp/astro-backend/requirements.txt /opt/astro/backend/
  sudo chown -R astro:astro /opt/astro/backend
  sudo python3.11 -m pip install -q -r /opt/astro/backend/requirements.txt
  sudo systemctl restart astro
"

# 2. Build + sync frontend
if [ -d frontend ]; then
  echo "→ Building frontend..."
  cd frontend
  npm install --silent
  npm run build --silent
  cd ..

  echo "→ Syncing frontend build..."
  rsync -avz --delete -e "ssh -i ${SSH_KEY} -o StrictHostKeyChecking=no" \
    frontend/dist/ "${REMOTE}:/tmp/astro-frontend/"

  ssh -i "${SSH_KEY}" "${REMOTE}" "
    sudo mkdir -p /opt/astro/frontend
    sudo cp -r /tmp/astro-frontend/. /opt/astro/frontend/
    sudo chown -R nginx:nginx /opt/astro/frontend
    sudo systemctl reload nginx
  "
fi

echo ""
echo "=== Deploy complete ==="
echo "Health check: curl http://${VM_IP}:8000/health"
echo "Frontend:     http://${VM_IP}"
