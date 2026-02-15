"""Golf flag detection using color-based segmentation and shape analysis.

Detects golf flags/flagsticks in images using a multi-stage pipeline:
1. Color segmentation in HSV space (red, white, yellow flags)
2. Contour detection and filtering by shape/aspect ratio
3. Flagstick line detection via Hough transform
4. Scoring and ranking of candidate detections
"""

import logging
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from golf_distance_rbm import config

logger = logging.getLogger(__name__)


@dataclass
class FlagDetection:
    """Result of golf flag detection in an image."""

    found: bool
    center_x: int = 0
    center_y: int = 0
    bbox: tuple = (0, 0, 0, 0)
    base_x: int = 0
    base_y: int = 0
    tip_x: int = 0
    tip_y: int = 0
    confidence: float = 0.0
    height_pixels: float = 0.0
    method: str = "color"


class FlagDetector:
    """Detects golf flags in images using computer vision techniques.

    Typical usage:
        detector = FlagDetector()
        result = detector.detect(image)
        if result.found:
            print(f"Flag at ({result.center_x}, {result.center_y})")
    """

    def __init__(self, use_yolo: bool = False, yolo_model_path: Optional[str] = None):
        self.use_yolo = use_yolo
        self._yolo_model = None

        if use_yolo and yolo_model_path:
            self._load_yolo(yolo_model_path)

    def _load_yolo(self, model_path: str):
        try:
            from ultralytics import YOLO  # type: ignore

            self._yolo_model = YOLO(model_path)
            logger.info(f"YOLO model loaded from {model_path}")
        except ImportError:
            logger.warning(
                "ultralytics not installed. pip install ultralytics. "
                "Falling back to color-based detection."
            )
            self.use_yolo = False

    def detect(self, image: np.ndarray) -> FlagDetection:
        color_result = self._detect_by_color(image)

        if self.use_yolo and self._yolo_model is not None:
            yolo_result = self._detect_by_yolo(image)
            if yolo_result.found and yolo_result.confidence > color_result.confidence:
                return yolo_result

        return color_result

    def _detect_by_color(self, image: np.ndarray) -> FlagDetection:
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        h, w = image.shape[:2]

        combined_mask = np.zeros((h, w), dtype=np.uint8)

        for color_name, ranges in config.FLAG_COLOR_RANGES.items():
            h_range, s_range, v_range = ranges["h"], ranges["s"], ranges["v"]
            lower = np.array([h_range[0], s_range[0], v_range[0]])
            upper = np.array([h_range[1], s_range[1], v_range[1]])
            mask = cv2.inRange(hsv, lower, upper)
            combined_mask = cv2.bitwise_or(combined_mask, mask)

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        combined_mask = cv2.morphologyEx(combined_mask, cv2.MORPH_CLOSE, kernel)
        combined_mask = cv2.morphologyEx(combined_mask, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(
            combined_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        if not contours:
            return self._detect_flagstick_only(image)

        best_candidate = None
        best_score = 0.0

        for contour in contours:
            area = cv2.contourArea(contour)
            if area < config.MIN_FLAG_AREA or area > config.MAX_FLAG_AREA:
                continue

            x, y, bw, bh = cv2.boundingRect(contour)
            aspect_ratio = bh / max(bw, 1)

            score = self._score_candidate(
                x, y, bw, bh, area, aspect_ratio, w, h, image
            )

            if score > best_score:
                best_score = score
                best_candidate = (x, y, bw, bh, contour)

        if best_candidate is None:
            return self._detect_flagstick_only(image)

        x, y, bw, bh, contour = best_candidate
        base_x, base_y = self._find_flagstick_base(image, x, y, bw, bh)

        return FlagDetection(
            found=True,
            center_x=x + bw // 2,
            center_y=y + bh // 2,
            bbox=(x, y, bw, bh),
            base_x=base_x,
            base_y=base_y,
            tip_x=x + bw // 2,
            tip_y=y,
            confidence=min(best_score, 1.0),
            height_pixels=float(bh),
            method="color",
        )

    def _score_candidate(
        self, x, y, bw, bh, area, aspect_ratio, img_w, img_h, image,
    ) -> float:
        score = 0.0

        if config.MIN_FLAG_ASPECT_RATIO <= aspect_ratio <= config.MAX_FLAG_ASPECT_RATIO:
            score += 0.3
        elif aspect_ratio > 1.0:
            score += 0.1

        center_x_norm = (x + bw / 2) / img_w
        center_y_norm = (y + bh / 2) / img_h

        h_score = 1.0 - abs(center_x_norm - 0.5) * 2
        score += h_score * 0.15

        if 0.15 < center_y_norm < 0.7:
            score += 0.2

        relative_area = area / (img_w * img_h)
        if 0.0001 < relative_area < 0.01:
            score += 0.2
        elif 0.00001 < relative_area < 0.05:
            score += 0.1

        stick_score = self._check_vertical_line_below(image, x, y, bw, bh)
        score += stick_score * 0.15

        return score

    def _check_vertical_line_below(self, image, x, y, bw, bh) -> float:
        h, w = image.shape[:2]
        center_x = x + bw // 2
        search_top = y + bh
        search_bottom = min(search_top + bh * 3, h)

        if search_top >= h:
            return 0.0

        strip_half_width = max(bw // 2, 10)
        x_start = max(0, center_x - strip_half_width)
        x_end = min(w, center_x + strip_half_width)

        strip = image[search_top:search_bottom, x_start:x_end]
        if strip.size == 0:
            return 0.0

        gray_strip = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray_strip, 50, 150)

        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 180, threshold=20, minLineLength=20, maxLineGap=10
        )

        if lines is None:
            return 0.0

        for line in lines:
            x1, y1, x2, y2 = line[0]
            if abs(x2 - x1) < 5:
                return 1.0

        return 0.3

    def _find_flagstick_base(self, image, x, y, bw, bh) -> tuple:
        h, w = image.shape[:2]
        center_x = x + bw // 2

        search_top = y + bh
        search_bottom = min(search_top + int(bh * 8), h - 1)

        if search_top >= h:
            return center_x, min(y + bh + 50, h - 1)

        strip_width = max(bw, 20)
        x_start = max(0, center_x - strip_width)
        x_end = min(w, center_x + strip_width)

        strip = image[search_top:search_bottom, x_start:x_end]
        if strip.size == 0:
            return center_x, search_top

        gray = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 30, 100)

        strip_center = strip_width

        for row in range(edges.shape[0] - 1, -1, -1):
            local_cols = np.where(edges[row] > 0)[0]
            for col in local_cols:
                if abs(col - strip_center) < strip_width // 2:
                    return center_x, search_top + row

        estimated_stick_length = bh * 5
        base_y = min(y + bh + int(estimated_stick_length), h - 1)
        return center_x, base_y

    def _detect_flagstick_only(self, image: np.ndarray) -> FlagDetection:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape

        roi = gray[: int(h * 0.7), :]
        edges = cv2.Canny(roi, 50, 150)

        lines = cv2.HoughLinesP(
            edges, rho=1, theta=np.pi / 180, threshold=40,
            minLineLength=30, maxLineGap=10,
        )

        if lines is None:
            return FlagDetection(found=False)

        best_line = None
        best_score = 0.0

        for line in lines:
            x1, y1, x2, y2 = line[0]
            dx = abs(x2 - x1)
            dy = abs(y2 - y1)

            if dy < 20 or dx > dy * 0.2:
                continue

            length = np.sqrt(dx**2 + dy**2)
            verticality = dy / max(length, 1)
            center_x = (x1 + x2) / 2
            center_dist = abs(center_x / w - 0.5)

            score = verticality * 0.5 + (1 - center_dist) * 0.3 + min(length / 200, 1) * 0.2

            if score > best_score:
                best_score = score
                best_line = (x1, y1, x2, y2)

        if best_line is None:
            return FlagDetection(found=False)

        x1, y1, x2, y2 = best_line
        cx = (x1 + x2) // 2
        cy = (y1 + y2) // 2
        top_y = min(y1, y2)
        bot_y = max(y1, y2)

        return FlagDetection(
            found=True, center_x=cx, center_y=cy,
            bbox=(cx - 5, top_y, 10, bot_y - top_y),
            base_x=cx, base_y=bot_y, tip_x=cx, tip_y=top_y,
            confidence=best_score * 0.6,
            height_pixels=float(bot_y - top_y), method="flagstick_line",
        )

    def _detect_by_yolo(self, image: np.ndarray) -> FlagDetection:
        if self._yolo_model is None:
            return FlagDetection(found=False)

        try:
            results = self._yolo_model(image, verbose=False)
            for result in results:
                for box in result.boxes:
                    cls_id = int(box.cls[0])
                    cls_name = result.names[cls_id]
                    if cls_name.lower() in ("golf_flag", "flag", "flagstick"):
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        conf = float(box.conf[0])
                        return FlagDetection(
                            found=True,
                            center_x=(x1 + x2) // 2, center_y=(y1 + y2) // 2,
                            bbox=(x1, y1, x2 - x1, y2 - y1),
                            base_x=(x1 + x2) // 2, base_y=y2,
                            tip_x=(x1 + x2) // 2, tip_y=y1,
                            confidence=conf,
                            height_pixels=float(y2 - y1), method="yolo",
                        )
        except Exception as e:
            logger.error(f"YOLO detection failed: {e}")

        return FlagDetection(found=False)

    def annotate_image(self, image: np.ndarray, detection: FlagDetection) -> np.ndarray:
        annotated = image.copy()

        if not detection.found:
            cv2.putText(
                annotated, "No flag detected", (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, config.ANNOTATION_FONT_SCALE,
                (0, 0, 255), config.ANNOTATION_THICKNESS,
            )
            return annotated

        x, y, bw, bh = detection.bbox
        color = config.ANNOTATION_COLOR

        cv2.rectangle(annotated, (x, y), (x + bw, y + bh), color, 2)
        cv2.line(
            annotated,
            (detection.tip_x, detection.tip_y),
            (detection.base_x, detection.base_y),
            (255, 255, 0), 2,
        )
        cv2.drawMarker(
            annotated, (detection.center_x, detection.center_y),
            color, cv2.MARKER_CROSS, 20, 2,
        )
        cv2.circle(annotated, (detection.base_x, detection.base_y), 6, (0, 0, 255), -1)

        label = f"Flag ({detection.confidence:.0%}) [{detection.method}]"
        cv2.putText(annotated, label, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        return annotated
