# ==========================================================================
# Golf Flag Distance API Server — GPU-optimized Docker image
#
# Build:   docker build -t golf-distance-rbm .
# Run:     docker run --gpus all -p 8000:8000 golf-distance-rbm
# ==========================================================================

# Stage 1: CUDA + PyTorch base
FROM nvidia/cuda:12.1.1-cudnn8-runtime-ubuntu22.04 AS base

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.10 \
    python3-pip \
    python3.10-venv \
    libgl1-mesa-glx \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN ln -sf /usr/bin/python3.10 /usr/bin/python && \
    ln -sf /usr/bin/python3.10 /usr/bin/python3

# Stage 2: Install Python dependencies
FROM base AS deps

WORKDIR /app

COPY requirements.txt .
COPY setup.py .
COPY pyproject.toml .
COPY MANIFEST.in .
COPY README.md .
COPY golf_distance_rbm/ golf_distance_rbm/

# Install PyTorch with CUDA support, then the package
RUN pip install --upgrade pip && \
    pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121 && \
    pip install timm && \
    pip install ".[server]"

# Pre-download the MiDaS model so first request is fast
RUN python -c "\
import torch; \
model = torch.hub.load('intel-isl/MiDaS', 'DPT_Large', trust_repo=True); \
print('MiDaS DPT_Large downloaded successfully')"

# Stage 3: Final image
FROM deps AS final

WORKDIR /app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Default: start the server on all interfaces
CMD ["python", "-m", "golf_distance_rbm.server", \
     "--host", "0.0.0.0", \
     "--port", "8000"]
