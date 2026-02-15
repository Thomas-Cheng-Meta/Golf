"""Ray-Ban Meta smart glasses image capture via Smartglasses Prototype SDK.

This module handles connecting to Ray-Ban Meta glasses and capturing
images/video frames for processing. It supports both single photo capture
and continuous livestream modes.

Requirements:
    - Ray-Ban Meta glasses paired and connected via WiFi
    - Developer Dock + device unlocked (adb root → maui sf nova → maui unlock)
    - Smartglasses Prototype SDK installed:
        cd ~/fbsource/arvr/libraries/externaldeviceinterface/integration/python
        ./install.sh
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Optional, Callable

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class GlassesConfig:
    """Configuration for Ray-Ban Meta glasses connection."""

    ip_address: str = "192.168.1.100"
    stream_width: int = 1280
    stream_height: int = 720
    stream_fps: int = 30
    photo_width: int = 4032
    photo_height: int = 3024
    connection_timeout: float = 10.0
    retry_attempts: int = 3


@dataclass
class CaptureResult:
    """Result from an image capture operation."""

    image: np.ndarray
    timestamp: float
    width: int
    height: int
    source: str = "rbm_glasses"
    metadata: dict = field(default_factory=dict)


class RBMCapture:
    """Captures images from Ray-Ban Meta smart glasses.

    Supports two modes:
    1. Single photo capture - high resolution snapshot
    2. Livestream - continuous video frames for real-time processing

    The SDK communicates with the glasses over WiFi. The glasses must be
    docked in the Developer Dock and unlocked for development access.
    """

    def __init__(self, config: Optional[GlassesConfig] = None):
        self.config = config or GlassesConfig()
        self._sdk_available = False
        self._client = None
        self._streaming = False
        self._frame_callback: Optional[Callable] = None
        self._try_import_sdk()

    def _try_import_sdk(self):
        """Attempt to import the Smartglasses Prototype SDK."""
        try:
            from externaldeviceinterface import EDIClient  # type: ignore

            self._sdk_module = EDIClient
            self._sdk_available = True
            logger.info("Smartglasses Prototype SDK loaded successfully")
        except ImportError:
            self._sdk_available = False
            logger.warning(
                "Smartglasses Prototype SDK not found. "
                "Install from: fbsource/arvr/libraries/"
                "externaldeviceinterface/integration/python/install.sh\n"
                "Falling back to simulated capture mode."
            )

    @property
    def is_connected(self) -> bool:
        return self._client is not None

    @property
    def sdk_available(self) -> bool:
        return self._sdk_available

    def connect(self) -> bool:
        """Establish connection to Ray-Ban Meta glasses.

        Returns:
            True if connection was successful, False otherwise.
        """
        if not self._sdk_available:
            logger.warning("SDK not available — using simulated mode")
            return False

        for attempt in range(self.config.retry_attempts):
            try:
                logger.info(
                    f"Connecting to glasses at {self.config.ip_address} "
                    f"(attempt {attempt + 1}/{self.config.retry_attempts})"
                )
                self._client = self._sdk_module(
                    ip=self.config.ip_address,
                    timeout=self.config.connection_timeout,
                )
                logger.info("Connected to Ray-Ban Meta glasses")
                return True
            except Exception as e:
                logger.error(f"Connection attempt {attempt + 1} failed: {e}")
                time.sleep(2)

        logger.error("Failed to connect to glasses after all retries")
        return False

    def capture_photo(self) -> Optional[CaptureResult]:
        """Capture a single high-resolution photo from the glasses.

        Returns:
            CaptureResult with the captured image, or None on failure.
        """
        if self._client:
            return self._capture_photo_sdk()
        else:
            return self._capture_photo_simulated()

    def _capture_photo_sdk(self) -> Optional[CaptureResult]:
        """Capture photo using the actual SDK."""
        try:
            logger.info("Capturing photo from Ray-Ban Meta glasses...")
            raw_data = self._client.capture_photo()

            image = cv2.imdecode(
                np.frombuffer(raw_data, dtype=np.uint8), cv2.IMREAD_COLOR
            )

            if image is None:
                logger.error("Failed to decode captured image")
                return None

            return CaptureResult(
                image=image,
                timestamp=time.time(),
                width=image.shape[1],
                height=image.shape[0],
                source="rbm_glasses",
                metadata={"mode": "photo", "ip": self.config.ip_address},
            )
        except Exception as e:
            logger.error(f"Photo capture failed: {e}")
            return None

    def _capture_photo_simulated(self) -> Optional[CaptureResult]:
        """Generate a simulated capture for testing without glasses."""
        logger.info("Generating simulated capture (no glasses connected)")
        w, h = self.config.photo_width, self.config.photo_height

        image = np.zeros((h, w, 3), dtype=np.uint8)

        # Sky (top third)
        image[: h // 3, :] = [200, 180, 135]

        # Fairway (middle + bottom)
        for y in range(h // 3, h):
            green_val = int(80 + (y - h // 3) * 80 / (2 * h // 3))
            image[y, :] = [30, green_val, 20]

        # Draw a simple flag in the distance
        flag_x = w // 2
        flag_base_y = h // 2
        flag_top_y = flag_base_y - 150

        cv2.line(image, (flag_x, flag_base_y), (flag_x, flag_top_y), (255, 255, 255), 3)

        pts = np.array(
            [
                [flag_x, flag_top_y],
                [flag_x + 60, flag_top_y + 30],
                [flag_x, flag_top_y + 60],
            ],
            np.int32,
        )
        cv2.fillPoly(image, [pts], (0, 0, 255))

        return CaptureResult(
            image=image,
            timestamp=time.time(),
            width=w,
            height=h,
            source="simulated",
            metadata={"mode": "simulated"},
        )

    def start_livestream(
        self, frame_callback: Callable[[CaptureResult], None]
    ) -> bool:
        """Start continuous video stream from glasses.

        Args:
            frame_callback: Function called with each new CaptureResult frame.

        Returns:
            True if stream started successfully.
        """
        self._frame_callback = frame_callback
        self._streaming = True

        if self._client:
            return self._start_stream_sdk()
        else:
            return self._start_stream_simulated()

    def _start_stream_sdk(self) -> bool:
        """Start livestream using actual SDK."""
        try:
            logger.info("Starting livestream from Ray-Ban Meta glasses...")

            def on_frame(raw_frame):
                if not self._streaming:
                    return
                image = cv2.imdecode(
                    np.frombuffer(raw_frame, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                if image is not None and self._frame_callback:
                    result = CaptureResult(
                        image=image,
                        timestamp=time.time(),
                        width=image.shape[1],
                        height=image.shape[0],
                        source="rbm_glasses",
                        metadata={"mode": "livestream"},
                    )
                    self._frame_callback(result)

            self._client.start_video_stream(
                callback=on_frame,
                width=self.config.stream_width,
                height=self.config.stream_height,
                fps=self.config.stream_fps,
            )
            return True
        except Exception as e:
            logger.error(f"Failed to start livestream: {e}")
            self._streaming = False
            return False

    def _start_stream_simulated(self) -> bool:
        """Simulate livestream using generated frames."""
        import threading

        logger.info("Starting simulated livestream...")

        def stream_loop():
            while self._streaming:
                result = self._capture_photo_simulated()
                if result and self._frame_callback:
                    result.image = cv2.resize(
                        result.image,
                        (self.config.stream_width, self.config.stream_height),
                    )
                    result.width = self.config.stream_width
                    result.height = self.config.stream_height
                    result.metadata["mode"] = "simulated_stream"
                    self._frame_callback(result)
                time.sleep(1.0 / self.config.stream_fps)

        thread = threading.Thread(target=stream_loop, daemon=True)
        thread.start()
        return True

    def stop_livestream(self):
        """Stop the current livestream."""
        self._streaming = False
        if self._client:
            try:
                self._client.stop_video_stream()
            except Exception as e:
                logger.warning(f"Error stopping stream: {e}")
        logger.info("Livestream stopped")

    def disconnect(self):
        """Disconnect from the glasses."""
        self.stop_livestream()
        if self._client:
            try:
                self._client.disconnect()
            except Exception:
                pass
            self._client = None
        logger.info("Disconnected from glasses")
