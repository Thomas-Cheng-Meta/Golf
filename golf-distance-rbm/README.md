# Golf Flag Distance Measurement — Ray-Ban Meta App

Measure the distance to the golf flag using Ray-Ban Meta smart glasses camera + AI depth estimation.

## Architecture

```
Ray-Ban Meta Glasses (camera)
        │
        ▼ (WiFi / Smartglasses Prototype SDK)
  Image Capture Service
        │
        ▼
  Golf Flag Detector (YOLOv8 / color-based detection)
        │
        ▼
  Depth Estimation (MetaDepth v2 / MiDaS fallback)
        │
        ▼
  Distance Calculation (metric depth at flag pixel + pinhole model)
        │
        ▼
  Voice Response → Ray-Ban Meta speaker
```

## Two Modes of Operation

### Mode 1: Meta AI Studio Integration (Voice-Triggered)
- User says: **"Hey Meta, how far is the flag?"**
- Glasses capture a photo via the "Look and…" flow
- Image processed through our pipeline
- Distance spoken back via glasses speaker

### Mode 2: Companion App (Real-Time)
- Continuous livestream from glasses via Smartglasses Prototype SDK
- Real-time flag detection + distance overlay
- Displayed on paired phone or streamed to glasses HUD

## Setup

### Prerequisites
- Python 3.8+
- Ray-Ban Meta glasses + Developer Dock (for on-device capture)
- GPU recommended (NVIDIA A100/V100 for MetaDepth v2, or CPU with MiDaS)

### Install as Package

```bash
cd golf-distance-rbm

# Editable install (recommended for development)
python -m pip install -e .

# Or install with optional extras
python -m pip install -e ".[voice]"     # adds pyttsx3 for TTS
python -m pip install -e ".[viz]"       # adds matplotlib
python -m pip install -e ".[yolo]"      # adds ultralytics YOLO
python -m pip install -e ".[all]"       # everything
```

### Install from requirements.txt (alternative)

```bash
python -m pip install -r requirements.txt
```

## Quick Start

```bash
# Simulated mode (no hardware or images needed)
python -m golf_distance_rbm.main --simulate

# Single image
python -m golf_distance_rbm.main --image golf_photo.jpg

# Use MetaDepth v2 backend (Meta-internal, metric depth)
python -m golf_distance_rbm.main --image photo.jpg --depth-model metadepth_v2

# Real-time mode with Ray-Ban Meta glasses
python -m golf_distance_rbm.main --live --glasses-ip 192.168.1.100

# Webcam test mode
python -m golf_distance_rbm.main --webcam

# Disable voice output
python -m golf_distance_rbm.main --simulate --no-voice

# Save annotated output image
python -m golf_distance_rbm.main --image photo.jpg -o result.jpg
```

If the `golf-distance` console script is on your PATH (check `C:\Python38\Scripts`
or `~/.local/bin`), you can also use:

```bash
golf-distance --simulate
golf-distance --image golf_photo.jpg --no-voice
```

## CLI Options

| Flag | Description |
|------|-------------|
| `--image PATH` | Process a single golf course image |
| `--simulate` | Generate a synthetic golf scene (no hardware needed) |
| `--live` | Real-time capture from Ray-Ban Meta glasses |
| `--webcam` | Use local webcam for testing |
| `--glasses-ip IP` | IP address of Ray-Ban Meta glasses (default: `192.168.1.100`) |
| `--depth-model {midas,metadepth_v2}` | Depth estimation backend (default: `midas`) |
| `--use-yolo` | Enable YOLO-based flag detection |
| `--yolo-model PATH` | Path to YOLO model weights |
| `--no-voice` | Disable voice/TTS output |
| `--output PATH` | Save annotated result image |
| `--webcam-id N` | Webcam device ID (default: `0`) |

## Project Structure

```
golf-distance-rbm/
├── README.md
├── requirements.txt
├── setup.py                           # Package setup (console_scripts, extras)
├── pyproject.toml                     # PEP 517/518 build config
├── MANIFEST.in                        # Source distribution rules
│
├── golf_distance_rbm/                 # Main package
│   ├── __init__.py                    # Package root (__version__, __author__)
│   ├── config.py                      # Configuration constants
│   ├── main.py                        # CLI entry point & pipeline orchestrator
│   ├── server.py                      # FastAPI server for DAT companion app integration
│   │
│   ├── capture/                       # Image acquisition
│   │   ├── __init__.py
│   │   ├── rbm_capture.py            # Ray-Ban Meta capture via Smartglasses SDK
│   │   └── file_capture.py           # Static image / video / webcam input
│   │
│   ├── detection/                     # Golf flag detection
│   │   ├── __init__.py
│   │   └── flag_detector.py          # HSV color segmentation + Hough lines + optional YOLO
│   │
│   ├── depth/                         # Monocular depth estimation
│   │   ├── __init__.py
│   │   ├── depth_estimator.py        # Abstract base class + factory
│   │   ├── midas_backend.py          # MiDaS DPT_Large (open-source, relative depth)
│   │   └── metadepth_backend.py      # MetaDepth v2 (Meta-internal, metric depth)
│   │
│   ├── distance/                      # Distance calculation
│   │   ├── __init__.py
│   │   └── calculator.py             # Metric depth sampling + pinhole camera model
│   │
│   └── output/                        # Results delivery
│       ├── __init__.py
│       ├── voice_output.py           # TTS via pyttsx3 / glasses speaker
│       └── visual_output.py          # Annotated image with depth colormap overlay
│
└── golf_distance_rbm.egg-info/        # Auto-generated by pip install -e .
```

## Depth Backends

### MiDaS (default, open-source)
- Model: DPT_Large (1.28 GB, auto-downloaded on first run)
- Output: relative/inverse depth (not metric)
- Distance method: pinhole camera model using known USGA flagstick height (2.13 m / 7 ft)
- Works on CPU (~4-7s per frame) or GPU (~50-100ms)

### MetaDepth v2 (Meta-internal)
- Output: metric depth in meters — more accurate distance estimates
- Distance method: direct depth map sampling at flag location
- Requires access request (see below)

## MetaDepth v2 Access (Meta Internal)

1. Request access via: https://forms.gle/xZdRRarTxi23Kaqc8
2. Download checkpoints from `mono_mld_release` Manifold bucket
3. Try Bento notebook N8534227 for depth estimation examples
4. Place model weights in `models/metadepth_v2/`

## Arccos Golf Integration

The existing Arccos Golf on AI Glasses (LAMA: L1417922PRV) provides GPS-based distances.
This project adds **camera-based visual distance estimation** as a complementary feature.

## Accuracy Notes

- Monocular depth estimation from a single camera has inherent limitations
- MiDaS (relative depth + pinhole model): ±10-20 yards typical
- MetaDepth v2 (metric depth): ±5-10 yards at 100-200 yard distances
- Best results in good lighting conditions with clearly visible flag
- GPS-based systems (like Arccos) are more accurate for absolute distance
- Camera-based estimation excels at relative distance and visual confirmation

## Graceful Degradation

The app is designed to run in any environment:

| Missing Component | Behavior |
|-------------------|----------|
| Ray-Ban Meta glasses | Falls back to simulated capture or file/webcam input |
| PyTorch (`torch`) | Depth estimation skipped; flag detection still works |
| pyttsx3 | Voice output disabled silently |
| YOLO model | Uses HSV color segmentation (default) |
| GPU | Runs on CPU (slower but functional) |

## DAT Integration / Server Mode

The FastAPI server module lets you run the pipeline as an HTTP API, designed for
integration with a **Device Access Toolkit (DAT) companion app** on iOS or Android.

### Architecture

```
Ray-Ban Meta Glasses
        │ (Bluetooth)
        ▼
DAT Companion App (phone)
        │ (HTTP / WebSocket)
        ▼
golf-distance-rbm FastAPI Server
        │
  detect flag → estimate depth → calculate distance
        │
        ▼
JSON response → Companion App → Glasses speaker
```

### Install & Start the Server

```bash
# Install server dependencies
python -m pip install -e ".[server]"

# Start the server
python -m golf_distance_rbm.server

# Custom host/port
python -m golf_distance_rbm.server --host 0.0.0.0 --port 8000

# Use MetaDepth v2 for better accuracy
python -m golf_distance_rbm.server --depth-model metadepth_v2
```

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Health check + server info |
| `/health` | GET | Readiness probe |
| `/docs` | GET | Swagger UI (interactive API docs) |
| `/api/measure` | POST | Full pipeline — upload image, get distance |
| `/api/measure/base64` | POST | Full pipeline — JSON body with base64 image |
| `/api/detect` | POST | Flag detection only (fast, no depth) |
| `/ws/stream` | WebSocket | Real-time frame streaming |

### Example: Single Image Measurement

```bash
# Upload a JPEG file
curl -X POST http://localhost:8000/api/measure \
  -F "image=@golf_photo.jpg"

# Base64-encoded image via JSON
curl -X POST http://localhost:8000/api/measure/base64 \
  -H "Content-Type: application/json" \
  -d '{"image_base64": "<base64-encoded-jpeg>"}'
```

### Example Response

```json
{
  "ok": true,
  "image_size": {"width": 4032, "height": 3024},
  "detection": {
    "found": true,
    "center_x": 2045,
    "center_y": 1437,
    "bbox": [1990, 1380, 110, 115],
    "base_x": 2045,
    "base_y": 1952,
    "confidence": 0.85,
    "height_pixels": 115.0,
    "method": "color"
  },
  "distance": {
    "distance_meters": 16.0,
    "distance_yards": 18.0,
    "confidence": 0.59,
    "method": "reference_height",
    "details": "Pinhole estimate: 16.2m | Flagstick: 115px -> 2.13m real | Blended: 16.0m"
  },
  "depth_available": true,
  "timing": {
    "detect_ms": 71.2,
    "depth_ms": 6890.5,
    "total_ms": 6962.3
  }
}
```

### WebSocket Streaming (Real-Time Mode)

For live camera streaming from a DAT companion app, connect to the WebSocket
endpoint and send raw JPEG frames as binary messages:

```python
import asyncio
import websockets

async def stream_frames():
    async with websockets.connect("ws://localhost:8000/ws/stream") as ws:
        while True:
            frame_bytes = capture_frame_from_dat()  # your DAT SDK capture
            await ws.send(frame_bytes)
            result = await ws.recv()
            print(result)  # JSON with distance measurement

asyncio.run(stream_frames())
```

### DAT Companion App Integration

In your DAT companion app (Android/iOS), the integration flow is:

1. **Capture**: Use the DAT SDK to access the glasses camera stream
2. **Encode**: JPEG-compress each frame
3. **Send**: POST to `/api/measure` (single shot) or stream via `/ws/stream` (live)
4. **Receive**: Parse the JSON response for distance
5. **Announce**: Play the distance through the glasses speaker using DAT audio API

See the [DAT documentation](https://wearables.developer.meta.com/docs/develop/) for
details on camera access and audio playback in your companion app.

## License

Internal / experimental project.
