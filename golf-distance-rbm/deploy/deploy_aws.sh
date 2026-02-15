#!/bin/bash
# ==========================================================================
# Golf Flag Distance — One-Click Cloud GPU Deployment
#
# Deploys the FastAPI server to an AWS EC2 GPU instance.
# Run this from your Mac or any machine with AWS CLI configured.
#
# Prerequisites:
#   - AWS CLI installed and configured (aws configure)
#   - An SSH key pair registered in AWS (default: golf-distance-key)
#   - Sufficient quota for g4dn instances in your region
#
# Usage:
#   chmod +x deploy_aws.sh
#   ./deploy_aws.sh
#
# Cost: ~$0.53/hr for g4dn.xlarge (NVIDIA T4 GPU, 4 vCPU, 16 GB RAM)
# ==========================================================================

set -euo pipefail

# Configuration — edit these
INSTANCE_TYPE="g4dn.xlarge"          # NVIDIA T4 GPU, $0.53/hr on-demand
REGION="us-east-1"
KEY_NAME="golf-distance-key"         # Your AWS SSH key pair name
SECURITY_GROUP_NAME="golf-distance-sg"
AMI_ID=""                            # Leave empty for auto-detect (Ubuntu 22.04 + CUDA)

echo "============================================================"
echo "  Golf Flag Distance — AWS GPU Deployment"
echo "============================================================"
echo "  Instance: $INSTANCE_TYPE"
echo "  Region:   $REGION"
echo "============================================================"
echo ""

# Step 1: Find the Deep Learning AMI (Ubuntu 22.04 + CUDA)
if [ -z "$AMI_ID" ]; then
    echo "[1/6] Finding AWS Deep Learning AMI..."
    AMI_ID=$(aws ec2 describe-images \
        --region "$REGION" \
        --owners amazon \
        --filters \
            "Name=name,Values=Deep Learning AMI GPU PyTorch*Ubuntu 22.04*" \
            "Name=state,Values=available" \
        --query 'sort_by(Images, &CreationDate)[-1].ImageId' \
        --output text)

    if [ "$AMI_ID" = "None" ] || [ -z "$AMI_ID" ]; then
        echo "  Could not find Deep Learning AMI. Using standard Ubuntu 22.04..."
        AMI_ID=$(aws ec2 describe-images \
            --region "$REGION" \
            --owners 099720109477 \
            --filters \
                "Name=name,Values=ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*" \
                "Name=state,Values=available" \
            --query 'sort_by(Images, &CreationDate)[-1].ImageId' \
            --output text)
    fi
    echo "  AMI: $AMI_ID"
fi

# Step 2: Create security group (if not exists)
echo "[2/6] Setting up security group..."
SG_ID=$(aws ec2 describe-security-groups \
    --region "$REGION" \
    --filters "Name=group-name,Values=$SECURITY_GROUP_NAME" \
    --query 'SecurityGroups[0].GroupId' \
    --output text 2>/dev/null || echo "None")

if [ "$SG_ID" = "None" ] || [ -z "$SG_ID" ]; then
    SG_ID=$(aws ec2 create-security-group \
        --region "$REGION" \
        --group-name "$SECURITY_GROUP_NAME" \
        --description "Golf Flag Distance API server" \
        --query 'GroupId' --output text)

    # Allow SSH (port 22) and API (port 8000) from anywhere
    aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG_ID" \
        --protocol tcp --port 22 --cidr 0.0.0.0/0
    aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG_ID" \
        --protocol tcp --port 8000 --cidr 0.0.0.0/0
    echo "  Created security group: $SG_ID"
else
    echo "  Using existing security group: $SG_ID"
fi

# Step 3: Create the cloud-init user data script
echo "[3/6] Preparing startup script..."
USER_DATA=$(cat <<'STARTUP'
#!/bin/bash
set -e

# Log everything
exec > /var/log/golf-distance-setup.log 2>&1
echo "=== Golf Distance Setup Starting ==="
date

# Install system dependencies
apt-get update
apt-get install -y python3-pip python3-venv git libgl1-mesa-glx libglib2.0-0

# Create app directory
mkdir -p /opt/golf-distance
cd /opt/golf-distance

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install PyTorch with CUDA
pip install --upgrade pip
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
pip install timm numpy opencv-python Pillow fastapi uvicorn python-multipart

# Clone or copy the app (using pip install from GitHub or local)
# Option A: If you push to GitHub:
#   pip install git+https://github.com/youruser/golf-distance-rbm.git[server]
# Option B: Install from the copied source
cat > install_app.py << 'PYEOF'
# Minimal inline install — creates the package structure
import subprocess, sys
subprocess.check_call([sys.executable, "-m", "pip", "install", "-e", ".[server]"])
PYEOF

# Pre-download MiDaS model
python -c "
import torch
model = torch.hub.load('intel-isl/MiDaS', 'DPT_Large', trust_repo=True)
print('MiDaS model downloaded')
print(f'CUDA available: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'GPU: {torch.cuda.get_device_name(0)}')
"

# Create systemd service for auto-start
cat > /etc/systemd/system/golf-distance.service << 'SVCEOF'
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
SVCEOF

systemctl daemon-reload
systemctl enable golf-distance
systemctl start golf-distance

echo "=== Golf Distance Setup Complete ==="
echo "Server running on port 8000"
date
STARTUP
)

# Step 4: Launch the instance
echo "[4/6] Launching GPU instance ($INSTANCE_TYPE)..."
INSTANCE_ID=$(aws ec2 run-instances \
    --region "$REGION" \
    --image-id "$AMI_ID" \
    --instance-type "$INSTANCE_TYPE" \
    --key-name "$KEY_NAME" \
    --security-group-ids "$SG_ID" \
    --block-device-mappings '[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":50,"VolumeType":"gp3"}}]' \
    --user-data "$USER_DATA" \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=golf-distance-server}]" \
    --query 'Instances[0].InstanceId' \
    --output text)

echo "  Instance ID: $INSTANCE_ID"

# Step 5: Wait for the instance to be running
echo "[5/6] Waiting for instance to start..."
aws ec2 wait instance-running --region "$REGION" --instance-ids "$INSTANCE_ID"

PUBLIC_IP=$(aws ec2 describe-instances \
    --region "$REGION" \
    --instance-ids "$INSTANCE_ID" \
    --query 'Reservations[0].Instances[0].PublicIpAddress' \
    --output text)

echo "  Public IP: $PUBLIC_IP"

# Step 6: Print connection info
echo ""
echo "[6/6] Deployment complete!"
echo ""
echo "============================================================"
echo "  Golf Flag Distance — Cloud Server"
echo "============================================================"
echo "  Instance  : $INSTANCE_ID"
echo "  Public IP : $PUBLIC_IP"
echo "  GPU       : NVIDIA T4 (16 GB)"
echo "  Cost      : ~\$0.53/hr (remember to stop when done!)"
echo "============================================================"
echo ""
echo "  Wait ~3-5 minutes for initial setup to complete, then:"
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
echo "  SSH access:"
echo "    ssh -i ~/.ssh/$KEY_NAME.pem ubuntu@$PUBLIC_IP"
echo "    sudo journalctl -u golf-distance -f    # view logs"
echo "    sudo cat /var/log/golf-distance-setup.log  # setup log"
echo ""
echo "  Update your iOS app SERVER_URL to:"
echo "    let SERVER_URL = \"http://$PUBLIC_IP:8000\""
echo ""
echo "  IMPORTANT: Stop the instance when not in use!"
echo "    aws ec2 stop-instances --instance-ids $INSTANCE_ID"
echo "    aws ec2 start-instances --instance-ids $INSTANCE_ID  # restart later"
echo "    aws ec2 terminate-instances --instance-ids $INSTANCE_ID  # delete"
echo "============================================================"
