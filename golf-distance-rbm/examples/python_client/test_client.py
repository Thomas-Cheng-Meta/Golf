"""Python test client for the Golf Flag Distance API server.

Demonstrates all three integration patterns:
  1. Single image upload (POST /api/measure)
  2. Base64 JSON request (POST /api/measure/base64)
  3. Real-time WebSocket streaming (WS /ws/stream)

Usage:
    # Test with a local image file
    python test_client.py --image golf_photo.jpg

    # Test with the server's simulated image
    python test_client.py --simulate

    # Real-time webcam streaming via WebSocket
    python test_client.py --stream

    # Custom server address
    python test_client.py --image photo.jpg --server http://192.168.1.50:8000
"""

import argparse
import base64
import json
import sys
import time
import urllib.request
import urllib.error


def measure_from_file(server_url: str, image_path: str) -> dict:
    """Upload an image file via multipart/form-data to /api/measure."""
    import mimetypes

    content_type = mimetypes.guess_type(image_path)[0] or "image/jpeg"
    boundary = "----GolfDistanceBoundary"

    with open(image_path, "rb") as f:
        image_data = f.read()

    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{image_path}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + image_data + f"\r\n--{boundary}--\r\n".encode()

    req = urllib.request.Request(
        f"{server_url}/api/measure",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    resp = urllib.request.urlopen(req, timeout=120)
    return json.loads(resp.read())


def measure_from_base64(server_url: str, image_path: str) -> dict:
    """Send an image as base64-encoded JSON to /api/measure/base64."""
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()

    payload = json.dumps({"image_base64": b64}).encode()
    req = urllib.request.Request(
        f"{server_url}/api/measure/base64",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    resp = urllib.request.urlopen(req, timeout=120)
    return json.loads(resp.read())


def detect_only(server_url: str, image_path: str) -> dict:
    """Upload image to /api/detect for fast flag detection (no depth)."""
    import mimetypes

    content_type = mimetypes.guess_type(image_path)[0] or "image/jpeg"
    boundary = "----GolfDistanceBoundary"

    with open(image_path, "rb") as f:
        image_data = f.read()

    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{image_path}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + image_data + f"\r\n--{boundary}--\r\n".encode()

    req = urllib.request.Request(
        f"{server_url}/api/detect",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    resp = urllib.request.urlopen(req, timeout=30)
    return json.loads(resp.read())


def stream_webcam(server_url: str, webcam_id: int = 0):
    """Stream webcam frames to the server via WebSocket (requires websockets)."""
    try:
        import asyncio
        import websockets
        import cv2
    except ImportError as e:
        print(f"Streaming requires additional packages: {e}")
        print("Install with: pip install websockets opencv-python")
        return

    ws_url = server_url.replace("http://", "ws://").replace("https://", "wss://")
    ws_url = f"{ws_url}/ws/stream"

    async def _stream():
        cap = cv2.VideoCapture(webcam_id)
        if not cap.isOpened():
            print(f"Could not open webcam {webcam_id}")
            return

        print(f"Streaming webcam to {ws_url} — press Ctrl+C to stop")

        async with websockets.connect(ws_url) as ws:
            frame_count = 0
            while True:
                ret, frame = cap.read()
                if not ret:
                    break

                _, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                await ws.send(jpeg.tobytes())

                resp_text = await ws.recv()
                result = json.loads(resp_text)

                frame_count += 1
                if result.get("ok") and result["detection"]["found"]:
                    d = result["distance"]
                    print(
                        f"[Frame {frame_count}] "
                        f"Flag found — {d['distance_yards']:.0f} yds "
                        f"({d['distance_meters']:.0f}m) "
                        f"confidence={d['confidence']:.0%} "
                        f"[{result['timing']['total_ms']:.0f}ms]"
                    )
                else:
                    print(f"[Frame {frame_count}] No flag detected")

                await asyncio.sleep(0.1)

        cap.release()

    asyncio.run(_stream())


def generate_simulated_image(path: str = "_simulated_golf.jpg"):
    """Generate a synthetic golf course image for testing."""
    import cv2
    import numpy as np

    img = np.zeros((1080, 1920, 3), dtype=np.uint8)

    # Sky
    for y in range(400):
        img[y, :] = [int(200 + 55 * (1 - y / 400)), int(150 + 50 * (1 - y / 400)), 80]

    # Fairway
    for y in range(400, 1080):
        img[y, :] = [30, int(140 + 40 * ((y - 400) / 680)), 20]

    # Red flag
    flag_x, flag_top = 960, 250
    pts = np.array([[flag_x, flag_top], [flag_x + 60, flag_top + 20], [flag_x, flag_top + 40]])
    cv2.fillPoly(img, [pts], (0, 0, 220))

    # Flagstick
    cv2.line(img, (flag_x, flag_top), (flag_x, 650), (220, 220, 220), 3)

    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return path


def print_result(result: dict, label: str = "Result"):
    """Pretty-print a measurement result."""
    print(f"\n{'=' * 60}")
    print(f"  {label}")
    print(f"{'=' * 60}")

    if not result.get("ok"):
        print(f"  ERROR: {result.get('error', 'Unknown error')}")
        return

    det = result["detection"]
    print(f"  Image size  : {result['image_size']['width']}x{result['image_size']['height']}")
    print(f"  Flag found  : {det['found']}")

    if det["found"]:
        print(f"  Flag center : ({det['center_x']}, {det['center_y']})")
        print(f"  Flag base   : ({det['base_x']}, {det['base_y']})")
        print(f"  Confidence  : {det['confidence']:.0%}")
        print(f"  Method      : {det['method']}")

    if "distance" in result:
        dist = result["distance"]
        print(f"  Distance    : {dist['distance_yards']:.1f} yards ({dist['distance_meters']:.1f}m)")
        print(f"  Confidence  : {dist['confidence']:.0%}")
        print(f"  Method      : {dist['method']}")
        if dist.get("details"):
            print(f"  Details     : {dist['details']}")

    t = result.get("timing", {})
    print(f"  Timing      : detect={t.get('detect_ms', 0):.0f}ms", end="")
    if "depth_ms" in t:
        print(f", depth={t['depth_ms']:.0f}ms", end="")
    print(f", total={t.get('total_ms', 0):.0f}ms")
    print(f"{'=' * 60}\n")


def main():
    parser = argparse.ArgumentParser(
        description="Golf Flag Distance — Python Test Client",
    )
    parser.add_argument("--server", type=str, default="http://localhost:8000",
                        help="Server URL (default: http://localhost:8000)")
    parser.add_argument("--image", type=str, help="Path to a golf course image")
    parser.add_argument("--simulate", action="store_true",
                        help="Generate and send a synthetic golf image")
    parser.add_argument("--stream", action="store_true",
                        help="Stream webcam frames via WebSocket")
    parser.add_argument("--detect-only", action="store_true",
                        help="Flag detection only (skip depth estimation)")
    parser.add_argument("--base64", action="store_true",
                        help="Use base64 JSON endpoint instead of multipart upload")
    parser.add_argument("--webcam-id", type=int, default=0,
                        help="Webcam device ID for --stream mode")
    args = parser.parse_args()

    # Check server health
    print(f"Connecting to {args.server}...")
    try:
        resp = urllib.request.urlopen(f"{args.server}/health", timeout=5)
        health = json.loads(resp.read())
        print(f"Server status: {health['status']}")
    except urllib.error.URLError as e:
        print(f"Could not reach server at {args.server}: {e}")
        print("Start the server with: python -m golf_distance_rbm.server")
        sys.exit(1)

    if args.stream:
        stream_webcam(args.server, args.webcam_id)
        return

    # Determine image path
    if args.simulate:
        image_path = generate_simulated_image()
        print(f"Generated simulated image: {image_path}")
    elif args.image:
        image_path = args.image
    else:
        print("No input specified. Use --image, --simulate, or --stream.")
        parser.print_help()
        sys.exit(1)

    # Run the request
    t0 = time.time()

    if args.detect_only:
        result = detect_only(args.server, image_path)
        print_result(result, "Flag Detection Only")
    elif args.base64:
        result = measure_from_base64(args.server, image_path)
        print_result(result, "Full Measurement (base64)")
    else:
        result = measure_from_file(args.server, image_path)
        print_result(result, "Full Measurement (file upload)")

    print(f"Round-trip time: {(time.time() - t0) * 1000:.0f}ms")


if __name__ == "__main__":
    main()
