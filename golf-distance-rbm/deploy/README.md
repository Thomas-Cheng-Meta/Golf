# Cloud GPU Deployment Guide

Deploy the Golf Flag Distance server to a cloud GPU for real-time use on the golf course.

## Performance Comparison

| Environment | Depth Estimation | Total per Request | Viable for Real-Time? |
|-------------|-----------------|-------------------|-----------------------|
| Windows PC (CPU) | ~1,700ms | ~1,750ms | Single-shot only |
| Cloud GPU (T4) | ~50-80ms | ~65-95ms | Yes, real-time streaming |
| Cloud GPU (A10G) | ~30-50ms | ~45-65ms | Yes, very smooth |
| Cloud GPU (A100) | ~15-25ms | ~30-40ms | Yes, instant |

## Deployment Options

### Option 1: One-Click AWS Deployment (Recommended)

Launches a `g4dn.xlarge` (NVIDIA T4, 16 GB VRAM) — **~$0.53/hr**.

**Prerequisites:**
- AWS CLI installed: `brew install awscli` (on Mac)
- AWS configured: `aws configure` (enter your access key + region)
- SSH key pair created: `aws ec2 create-key-pair --key-name golf-distance-key --query 'KeyMaterial' --output text > ~/.ssh/golf-distance-key.pem && chmod 400 ~/.ssh/golf-distance-key.pem`

**Deploy:**
```bash
cd golf-distance-rbm/deploy
chmod +x deploy_aws.sh
./deploy_aws.sh
```

The script will:
1. Find the latest AWS Deep Learning AMI (Ubuntu 22.04 + CUDA)
2. Create a security group (ports 22 + 8000)
3. Launch a GPU instance with auto-setup user data
4. Print the public IP when ready

**After deployment (~3-5 min for initial setup):**
```bash
curl http://YOUR_GPU_IP:8000/health
# {"status":"ok"}
```

### Option 2: SSH Deploy to Any GPU Server

Works with AWS, GCP, Azure, Lambda Labs, RunPod, Vast.ai, or any Linux machine.

**Deploy:**
```bash
cd golf-distance-rbm/deploy
chmod +x deploy_ssh.sh

# To an AWS instance
./deploy_ssh.sh -i ~/.ssh/golf-distance-key.pem ubuntu@34.123.45.67

# To a Lambda Labs instance
./deploy_ssh.sh ubuntu@lambda-gpu-ip

# To any Linux GPU machine
./deploy_ssh.sh user@your-server-ip
```

The script will:
1. Upload the code via SCP
2. Install PyTorch (auto-detects GPU vs CPU)
3. Pre-download the MiDaS model
4. Set up a systemd service (auto-restarts on crash/reboot)

### Option 3: Docker

**Build locally:**
```bash
cd golf-distance-rbm
docker build -t golf-distance-rbm .
```

**Run with GPU:**
```bash
docker run --gpus all -p 8000:8000 golf-distance-rbm
```

**Run on cloud (push to registry first):**
```bash
docker tag golf-distance-rbm:latest YOUR_REGISTRY/golf-distance-rbm:latest
docker push YOUR_REGISTRY/golf-distance-rbm:latest

# On cloud GPU instance:
docker pull YOUR_REGISTRY/golf-distance-rbm:latest
docker run --gpus all -p 8000:8000 YOUR_REGISTRY/golf-distance-rbm:latest
```

## Quick Provider Comparison

| Provider | GPU | $/hr | How to Get |
|----------|-----|------|------------|
| **AWS g4dn.xlarge** | T4 (16 GB) | $0.53 | `deploy_aws.sh` |
| **AWS g5.xlarge** | A10G (24 GB) | $1.01 | Edit INSTANCE_TYPE in script |
| **GCP a2-highgpu-1g** | A100 (40 GB) | $3.67 | Manual or gcloud CLI |
| **Lambda Labs** | A10 (24 GB) | $0.75 | cloud.lambdalabs.com |
| **RunPod** | A40 (48 GB) | $0.44 | runpod.io |
| **Vast.ai** | Various | $0.10+ | vast.ai (cheapest) |

## Update Your iOS App

After deployment, update the server URL in your Xcode project:

```swift
// In ViewController.swift, change:
let SERVER_URL = "http://YOUR_CLOUD_GPU_IP:8000"
```

## Cost Management

**IMPORTANT:** GPU instances are expensive when left running!

```bash
# Stop the instance (keeps data, stops billing for compute)
aws ec2 stop-instances --instance-ids i-1234567890abcdef0

# Start it again when going to the golf course
aws ec2 start-instances --instance-ids i-1234567890abcdef0
# Note: public IP may change — check with:
aws ec2 describe-instances --instance-ids i-1234567890abcdef0 \
    --query 'Reservations[0].Instances[0].PublicIpAddress' --output text

# Delete everything when done
aws ec2 terminate-instances --instance-ids i-1234567890abcdef0
```

**Estimated cost for a round of golf:**
- 4 hours × $0.53/hr = **~$2.12** (T4 instance)
- Plus ~$0.50 for 50 GB EBS storage/month

## Monitoring

```bash
# SSH into the server
ssh -i ~/.ssh/golf-distance-key.pem ubuntu@YOUR_GPU_IP

# View live server logs
sudo journalctl -u golf-distance -f

# Check setup log (first boot only)
sudo cat /var/log/golf-distance-setup.log

# Check GPU utilization
nvidia-smi

# Restart the service
sudo systemctl restart golf-distance
```

## Security Notes

The default setup opens port 8000 to the entire internet (`0.0.0.0/0`).
For production use, consider:
- Restricting the security group to your phone's IP range
- Adding HTTPS via nginx + Let's Encrypt
- Adding API key authentication to the server
- Using a VPN between phone and server
