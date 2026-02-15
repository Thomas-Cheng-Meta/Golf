#!/bin/bash
# ==========================================================================
# Golf Flag Distance — Manual SSH Deployment
#
# Uploads code and sets up the server on any Linux GPU machine via SSH.
# Works with AWS, GCP, Azure, Lambda Labs, RunPod, Vast.ai, etc.
#
# Usage:
#   chmod +x deploy_ssh.sh
#   ./deploy_ssh.sh ubuntu@YOUR_GPU_SERVER_IP
#   ./deploy_ssh.sh -i ~/.ssh/mykey.pem ubuntu@34.123.45.67
# ==========================================================================

set -euo pipefail

# Parse SSH args
SSH_ARGS=()
while [[ $# -gt 1 ]]; do
    SSH_ARGS+=("$1")
    shift
done
TARGET="$1"

if [ -z "$TARGET" ]; then
    echo "Usage: $0 [ssh-options] user@host"
    echo "Example: $0 ubuntu@34.123.45.67"
    echo "Example: $0 -i ~/.ssh/key.pem ubuntu@34.123.45.67"
    exit 1
fi

# Find the project root (one level up from deploy/)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

echo "============================================================"
echo "  Golf Flag Distance — SSH Deployment"
echo "============================================================"
echo "  Target: $TARGET"
echo "  Source: $PROJECT_DIR"
echo "============================================================"
echo ""

# Step 1: Upload the code
echo "[1/4] Uploading code to server..."
ssh "${SSH_ARGS[@]}" "$TARGET" "mkdir -p /opt/golf-distance"
scp "${SSH_ARGS[@]}" -r \
    "$PROJECT_DIR/golf_distance_rbm" \
    "$PROJECT_DIR/setup.py" \
    "$PROJECT_DIR/pyproject.toml" \
    "$PROJECT_DIR/requirements.txt" \
    "$PROJECT_DIR/README.md" \
    "$PROJECT_DIR/MANIFEST.in" \
    "$TARGET:/opt/golf-distance/"
echo "  Code uploaded."

# Step 2: Install dependencies on the server
echo "[2/4] Installing dependencies (this may take a few minutes)..."
ssh "${SSH_ARGS[@]}" "$TARGET" << 'REMOTE'
set -e
cd /opt/golf-distance

# Create venv if not exists
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate

pip install --upgrade pip

# Detect if CUDA is available and install appropriate PyTorch
if command -v nvidia-smi &> /dev/null; then
    echo "GPU detected — installing PyTorch with CUDA..."
    nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
    pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
else
    echo "No GPU detected — installing CPU PyTorch..."
    pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
fi

pip install timm
pip install -e ".[server]"

# Install system deps for OpenCV if needed
if ! python -c "import cv2" 2>/dev/null; then
    sudo apt-get update && sudo apt-get install -y libgl1-mesa-glx libglib2.0-0
fi

echo "Dependencies installed."
REMOTE

# Step 3: Pre-download MiDaS model
echo "[3/4] Pre-downloading MiDaS model..."
ssh "${SSH_ARGS[@]}" "$TARGET" << 'REMOTE'
cd /opt/golf-distance
source venv/bin/activate
python -c "
import torch
print(f'CUDA available: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'GPU: {torch.cuda.get_device_name(0)}')
model = torch.hub.load('intel-isl/MiDaS', 'DPT_Large', trust_repo=True)
print('MiDaS DPT_Large downloaded successfully')
"
REMOTE

# Step 4: Create systemd service and start
echo "[4/4] Setting up systemd service..."
ssh "${SSH_ARGS[@]}" "$TARGET" << 'REMOTE'
sudo tee /etc/systemd/system/golf-distance.service > /dev/null << 'SVC'
[Unit]
Description=Golf Flag Distance API Server
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/golf-distance
ExecStart=/opt/golf-distance/venv/bin/python -m golf_distance_rbm.server --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
SVC

sudo systemctl daemon-reload
sudo systemctl enable golf-distance
sudo systemctl restart golf-distance
sleep 3
sudo systemctl status golf-distance --no-pager
REMOTE

# Get the public IP
PUBLIC_IP=$(echo "$TARGET" | cut -d'@' -f2)

echo ""
echo "============================================================"
echo "  Deployment Complete!"
echo "============================================================"
echo ""
echo "  Health check:"
echo "    curl http://$PUBLIC_IP:8000/health"
echo ""
echo "  Test measurement:"
echo "    curl -X POST http://$PUBLIC_IP:8000/api/measure -F 'image=@golf_photo.jpg'"
echo ""
echo "  Swagger UI:"
echo "    http://$PUBLIC_IP:8000/docs"
echo ""
echo "  Server logs:"
echo "    ssh ${SSH_ARGS[*]} $TARGET 'sudo journalctl -u golf-distance -f'"
echo ""
echo "  Update your iOS app:"
echo "    let SERVER_URL = \"http://$PUBLIC_IP:8000\""
echo ""
echo "============================================================"
