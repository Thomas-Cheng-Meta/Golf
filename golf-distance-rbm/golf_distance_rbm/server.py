"""FastAPI server for Golf Flag Distance Measurement.

Receives camera frames from a DAT companion app (or any HTTP client),
runs the detection + depth + distance pipeline, and returns JSON results.

Usage:
    # Install server dependencies
    python -m pip install -e ".[server]"

    # Start the server
    python -m golf_distance_rbm.server
    python -m golf_distance_rbm.server --host 0.0.0.0 --port 8000
    python -m golf_distance_rbm.server --depth-model metadepth_v2

Endpoints:
    GET  /                      Health check + server info
    GET  /health                Health / readiness probe
    POST /api/measure           Single image → distance measurement
    POST /api/detect            Single image → flag detection only (no depth)
    WebSocket /ws/stream        Real-time frame stream for live mode
"""

import argparse
import asyncio
import base64
import io
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Optional

import cv2
import numpy as np
from PIL import Image

from golf_distance_rbm import __version__, config
from golf_distance_rbm.detection.flag_detector import FlagDetector, FlagDetection
from golf_distance_rbm.depth.depth_estimator import create_depth_estimator, DepthEstimator
from golf_distance_rbm.distance.calculator import DistanceCalculator, DistanceResult

logger = logging.getLogger("golf_distance.server")

_flag_detector: Optional[FlagDetector] = None
_depth_estimator: Optional[DepthEstimator] = None
_distance_calculator: Optional[DistanceCalculator] = None
_server_args: Optional[argparse.Namespace] = None


def _init_pipeline():
    """Initialize the ML pipeline components (called once at startup)."""
    global _flag_detector, _depth_estimator, _distance_calculator

    depth_model = getattr(_server_args, "depth_model", "midas")
    use_yolo = getattr(_server_args, "use_yolo", False)
    yolo_model = getattr(_server_args, "yolo_model", None)

    logger.info("Initializing pipeline components...")
    _flag_detector = FlagDetector(use_yolo=use_yolo, yolo_model_path=yolo_model)
    _depth_estimator = create_depth_estimator(depth_model)
    _distance_calculator = DistanceCalculator()
    logger.info(
        f"Pipeline ready — detector=color, depth={_depth_estimator.name}, "
        f"yolo={'ON' if use_yolo else 'OFF'}"
    )


def _decode_image(raw_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes (JPEG/PNG/etc.) into a BGR numpy array."""
    nparr = np.frombuffer(raw_bytes, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not decode image — unsupported format or corrupt data")
    return image


def _run_pipeline(image: np.ndarray, skip_depth: bool = False) -> dict:
    """Run the full measurement pipeline on a single frame.

    Returns a dict with detection, distance, depth availability, and timing.
    """
    t_start = time.time()

    t0 = time.time()
    detection = _flag_detector.detect(image)
    t_detect = time.time() - t0

    depth_map = None
    t_depth = 0.0
    depth_available = False

    if not skip_depth:
        t0 = time.time()
        try:
            depth_map = _depth_estimator.estimate(image)
            depth_available = depth_map is not None
        except ImportError as e:
            logger.warning(f"Depth estimation unavailable: {e}")
        except Exception as e:
            logger.error(f"Depth estimation failed: {e}")
        t_depth = time.time() - t0

    distance = DistanceResult(
        distance_meters=0, distance_yards=0, confidence=0,
        method="none", details="No measurement available.",
    )
    if depth_map is not None and detection.found:
        distance = _distance_calculator.calculate(
            depth_map, detection, _depth_estimator.is_metric()
        )

    t_total = time.time() - t_start

    return {
        "detection": _serialize_detection(detection),
        "distance": _serialize_distance(distance),
        "depth_available": depth_available,
        "timing": {
            "detect_ms": round(t_detect * 1000, 1),
            "depth_ms": round(t_depth * 1000, 1),
            "total_ms": round(t_total * 1000, 1),
        },
    }


def _serialize_detection(d: FlagDetection) -> dict:
    return {
        "found": d.found,
        "center_x": d.center_x,
        "center_y": d.center_y,
        "bbox": list(d.bbox),
        "base_x": d.base_x,
        "base_y": d.base_y,
        "tip_x": d.tip_x,
        "tip_y": d.tip_y,
        "confidence": d.confidence,
        "height_pixels": d.height_pixels,
        "method": d.method,
    }


def _serialize_distance(d: DistanceResult) -> dict:
    return {
        "distance_meters": d.distance_meters,
        "distance_yards": d.distance_yards,
        "confidence": d.confidence,
        "method": d.method,
        "raw_depth_value": d.raw_depth_value,
        "details": d.details,
    }


def create_app() -> "FastAPI":
    """Build and return the FastAPI application."""
    from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse

    @asynccontextmanager
    async def lifespan(app):
        _init_pipeline()
        yield

    app = FastAPI(
        title="Golf Flag Distance API",
        description=(
            "Measure the distance to a golf flag from a camera image. "
            "Designed for integration with the Ray-Ban Meta Device Access Toolkit."
        ),
        version=__version__,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------
    # GET /  —  Health check & server info
    # ------------------------------------------------------------------
    @app.get("/")
    async def root():
        return {
            "service": "golf-flag-distance",
            "version": __version__,
            "depth_backend": _depth_estimator.name if _depth_estimator else "not loaded",
            "status": "ready",
        }

    # ------------------------------------------------------------------
    # GET /health  —  Readiness probe
    # ------------------------------------------------------------------
    @app.get("/health")
    async def health():
        return {"status": "ok"}

    # ------------------------------------------------------------------
    # POST /api/measure  —  Full pipeline: detect + depth + distance
    #
    # Accepts:
    #   - multipart/form-data  with field "image" (JPEG/PNG file upload)
    #   - application/json     with field "image_base64" (base64-encoded image)
    # ------------------------------------------------------------------
    @app.post("/api/measure")
    async def measure(image: Optional[UploadFile] = File(None)):
        if image is not None:
            raw = await image.read()
        else:
            from fastapi import Request
            request = Request(scope={"type": "http"})
            return JSONResponse(
                status_code=400,
                content={"error": "No image provided. Send as multipart 'image' field."},
            )

        try:
            img_array = _decode_image(raw)
        except ValueError as e:
            return JSONResponse(status_code=400, content={"error": str(e)})

        result = _run_pipeline(img_array)

        return {
            "ok": True,
            "image_size": {"width": img_array.shape[1], "height": img_array.shape[0]},
            **result,
        }

    # ------------------------------------------------------------------
    # POST /api/measure/base64  —  Full pipeline via JSON body
    # ------------------------------------------------------------------
    @app.post("/api/measure/base64")
    async def measure_base64(payload: dict):
        image_b64 = payload.get("image_base64", "")
        if not image_b64:
            return JSONResponse(
                status_code=400,
                content={"error": "Missing 'image_base64' field in JSON body."},
            )

        try:
            raw = base64.b64decode(image_b64)
            img_array = _decode_image(raw)
        except Exception as e:
            return JSONResponse(
                status_code=400,
                content={"error": f"Could not decode base64 image: {e}"},
            )

        result = _run_pipeline(img_array)

        return {
            "ok": True,
            "image_size": {"width": img_array.shape[1], "height": img_array.shape[0]},
            **result,
        }

    # ------------------------------------------------------------------
    # POST /api/detect  —  Flag detection only (no depth, fast)
    # ------------------------------------------------------------------
    @app.post("/api/detect")
    async def detect_only(image: UploadFile = File(...)):
        raw = await image.read()
        try:
            img_array = _decode_image(raw)
        except ValueError as e:
            return JSONResponse(status_code=400, content={"error": str(e)})

        t0 = time.time()
        detection = _flag_detector.detect(img_array)
        elapsed = time.time() - t0

        return {
            "ok": True,
            "image_size": {"width": img_array.shape[1], "height": img_array.shape[0]},
            "detection": _serialize_detection(detection),
            "timing": {"detect_ms": round(elapsed * 1000, 1)},
        }

    # ------------------------------------------------------------------
    # WebSocket /ws/stream  —  Real-time frame streaming
    #
    # Protocol:
    #   Client sends: raw JPEG bytes per frame (binary message)
    #   Server replies: JSON measurement result per frame
    # ------------------------------------------------------------------
    @app.websocket("/ws/stream")
    async def ws_stream(websocket: WebSocket):
        await websocket.accept()
        logger.info("WebSocket client connected")
        _distance_calculator.reset_history()

        try:
            while True:
                raw = await websocket.receive_bytes()
                try:
                    img_array = _decode_image(raw)
                except ValueError as e:
                    await websocket.send_json({"ok": False, "error": str(e)})
                    continue

                result = _run_pipeline(img_array)
                await websocket.send_json({"ok": True, **result})

        except WebSocketDisconnect:
            logger.info("WebSocket client disconnected")
        except Exception as e:
            logger.error(f"WebSocket error: {e}")

    return app


def parse_server_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Golf Flag Distance API Server (FastAPI + Uvicorn)",
    )
    parser.add_argument("--host", type=str, default="0.0.0.0",
                        help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000,
                        help="Bind port (default: 8000)")
    parser.add_argument("--depth-model", type=str, default="midas",
                        choices=["midas", "metadepth_v2"],
                        help="Depth estimation backend (default: midas)")
    parser.add_argument("--use-yolo", action="store_true",
                        help="Use YOLO-based flag detection")
    parser.add_argument("--yolo-model", type=str, default=None,
                        help="Path to YOLO model weights")
    parser.add_argument("--reload", action="store_true",
                        help="Enable auto-reload for development")
    parser.add_argument("--workers", type=int, default=1,
                        help="Number of Uvicorn workers (default: 1)")
    return parser.parse_args()


def main():
    global _server_args

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    _server_args = parse_server_args()

    print()
    print("=" * 60)
    print("  Golf Flag Distance API Server")
    print("=" * 60)
    print(f"  Version     : {__version__}")
    print(f"  Depth model : {_server_args.depth_model}")
    print(f"  Bind        : {_server_args.host}:{_server_args.port}")
    print(f"  Workers     : {_server_args.workers}")
    print("=" * 60)
    print()
    print("  Endpoints:")
    print(f"    GET  http://{_server_args.host}:{_server_args.port}/")
    print(f"    GET  http://{_server_args.host}:{_server_args.port}/health")
    print(f"    GET  http://{_server_args.host}:{_server_args.port}/docs       (Swagger UI)")
    print(f"    POST http://{_server_args.host}:{_server_args.port}/api/measure")
    print(f"    POST http://{_server_args.host}:{_server_args.port}/api/measure/base64")
    print(f"    POST http://{_server_args.host}:{_server_args.port}/api/detect")
    print(f"    WS   ws://{_server_args.host}:{_server_args.port}/ws/stream")
    print()

    import uvicorn  # type: ignore

    uvicorn.run(
        "golf_distance_rbm.server:create_app",
        factory=True,
        host=_server_args.host,
        port=_server_args.port,
        reload=_server_args.reload,
        workers=_server_args.workers,
        log_level="info",
    )


if __name__ == "__main__":
    main()
