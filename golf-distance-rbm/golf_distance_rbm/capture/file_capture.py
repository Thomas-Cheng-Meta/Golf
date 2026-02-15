"""File-based image capture for testing without glasses hardware."""

import logging
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from golf_distance_rbm.capture.rbm_capture import CaptureResult

logger = logging.getLogger(__name__)


class FileCapture:
    """Load images from files or webcam for testing the pipeline.

    Use this when you don't have Ray-Ban Meta glasses connected.
    Supports single images, video files, and local webcam input.
    """

    def __init__(self):
        self._video_cap: Optional[cv2.VideoCapture] = None

    def load_image(self, path: str) -> Optional[CaptureResult]:
        """Load a single image from disk.

        Args:
            path: Path to the image file (JPEG, PNG, etc.)

        Returns:
            CaptureResult with the loaded image, or None if loading fails.
        """
        image_path = Path(path)
        if not image_path.exists():
            logger.error(f"Image file not found: {path}")
            return None

        image = cv2.imread(str(image_path))
        if image is None:
            logger.error(f"Failed to read image: {path}")
            return None

        logger.info(f"Loaded image: {path} ({image.shape[1]}x{image.shape[0]})")

        return CaptureResult(
            image=image,
            timestamp=image_path.stat().st_mtime,
            width=image.shape[1],
            height=image.shape[0],
            source="file",
            metadata={"path": str(image_path.resolve())},
        )

    def load_video_frame(self, path: str) -> Optional[CaptureResult]:
        """Load the next frame from a video file."""
        import time

        if self._video_cap is None:
            self._video_cap = cv2.VideoCapture(path)
            if not self._video_cap.isOpened():
                logger.error(f"Failed to open video: {path}")
                self._video_cap = None
                return None

        ret, frame = self._video_cap.read()
        if not ret:
            logger.info("End of video reached")
            self._video_cap.release()
            self._video_cap = None
            return None

        return CaptureResult(
            image=frame,
            timestamp=time.time(),
            width=frame.shape[1],
            height=frame.shape[0],
            source="video_file",
            metadata={"path": path},
        )

    def capture_webcam(self, camera_id: int = 0) -> Optional[CaptureResult]:
        """Capture a frame from the local webcam."""
        import time

        if self._video_cap is None:
            self._video_cap = cv2.VideoCapture(camera_id)
            if not self._video_cap.isOpened():
                logger.error(f"Failed to open webcam {camera_id}")
                self._video_cap = None
                return None

        ret, frame = self._video_cap.read()
        if not ret:
            logger.error("Failed to capture webcam frame")
            return None

        return CaptureResult(
            image=frame,
            timestamp=time.time(),
            width=frame.shape[1],
            height=frame.shape[0],
            source="webcam",
            metadata={"camera_id": camera_id},
        )

    def release(self):
        """Release video capture resources."""
        if self._video_cap is not None:
            self._video_cap.release()
            self._video_cap = None
