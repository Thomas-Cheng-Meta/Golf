"""Visual output — annotated images with depth overlays and distance labels."""

import logging
from typing import Optional

import cv2
import numpy as np

from golf_distance_rbm import config
from golf_distance_rbm.detection.flag_detector import FlagDetection
from golf_distance_rbm.distance.calculator import DistanceResult

logger = logging.getLogger(__name__)


class VisualOutput:
    """Creates annotated visualization images for distance measurements."""

    def create_output(
        self, image: np.ndarray, depth_map: Optional[np.ndarray],
        detection: FlagDetection, distance: DistanceResult,
    ) -> np.ndarray:
        h, w = image.shape[:2]

        if config.SHOW_DEPTH_MAP and depth_map is not None:
            output = self._create_side_by_side(image, depth_map)
        else:
            output = image.copy()

        self._draw_detection(output, detection, w)
        self._draw_distance_label(output, detection, distance)
        self._draw_info_panel(output, distance)

        return output

    def _create_side_by_side(self, image, depth_map) -> np.ndarray:
        h, w = image.shape[:2]
        depth_vis = self._colorize_depth(depth_map, (w, h))
        combined = np.hstack([image, depth_vis])

        cv2.putText(combined, "Camera View", (10, 25),
                     cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.putText(combined, "Depth Map", (w + 10, 25),
                     cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        return combined

    def _colorize_depth(self, depth_map, target_size) -> np.ndarray:
        d = depth_map.copy()
        d = d - d.min()
        if d.max() > 0:
            d = d / d.max()

        depth_uint8 = (d * 255).astype(np.uint8)
        depth_resized = cv2.resize(depth_uint8, target_size)
        return cv2.applyColorMap(depth_resized, cv2.COLORMAP_TURBO)

    def _draw_detection(self, image, detection, orig_width):
        if not detection.found:
            return

        color = config.ANNOTATION_COLOR
        x, y, bw, bh = detection.bbox

        cv2.rectangle(image, (x, y), (x + bw, y + bh), color, 2)
        cv2.line(image, (detection.tip_x, detection.tip_y),
                 (detection.base_x, detection.base_y), (0, 255, 255), 2)
        cv2.circle(image, (detection.base_x, detection.base_y), 8, (0, 0, 255), -1)
        cv2.circle(image, (detection.base_x, detection.base_y), 8, (255, 255, 255), 2)

        if image.shape[1] > orig_width:
            cv2.circle(image, (detection.base_x + orig_width, detection.base_y),
                       8, (0, 0, 255), -1)

    def _draw_distance_label(self, image, detection, distance):
        if not detection.found or distance.confidence < 0.1:
            return

        if config.OUTPUT_UNIT == "yards":
            text = f"{distance.distance_yards:.0f} yds"
        else:
            text = f"{distance.distance_meters:.0f} m"

        label_x = detection.tip_x - 40
        label_y = detection.tip_y - 30

        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
        cv2.rectangle(image, (label_x - 5, label_y - th - 10),
                       (label_x + tw + 10, label_y + 5), (0, 0, 0), -1)
        cv2.rectangle(image, (label_x - 5, label_y - th - 10),
                       (label_x + tw + 10, label_y + 5), config.ANNOTATION_COLOR, 2)
        cv2.putText(image, text, (label_x, label_y),
                     cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)

    def _draw_info_panel(self, image, distance):
        h, w = image.shape[:2]
        panel_height = 80
        panel_y = h - panel_height

        overlay = image.copy()
        cv2.rectangle(overlay, (0, panel_y), (w, h), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.7, image, 0.3, 0, image)

        if config.OUTPUT_UNIT == "yards":
            dist_text = f"Distance: {distance.distance_yards:.0f} yards ({distance.distance_meters:.0f}m)"
        else:
            dist_text = f"Distance: {distance.distance_meters:.0f}m ({distance.distance_yards:.0f} yards)"

        cv2.putText(image, dist_text, (10, panel_y + 25),
                     cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

        conf_text = f"Confidence: {distance.confidence:.0%}"
        cv2.putText(image, conf_text, (10, panel_y + 50),
                     cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

        bar_x, bar_w, bar_h, bar_y = 200, 150, 12, panel_y + 40
        cv2.rectangle(image, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (100, 100, 100), -1)
        fill_w = int(bar_w * distance.confidence)
        bar_color = (0, 255, 0) if distance.confidence > 0.6 else (0, 200, 255)
        cv2.rectangle(image, (bar_x, bar_y), (bar_x + fill_w, bar_y + bar_h), bar_color, -1)

        cv2.putText(image, f"Method: {distance.method}", (10, panel_y + 70),
                     cv2.FONT_HERSHEY_SIMPLEX, 0.4, (150, 150, 150), 1)

    def save_output(self, image, path: str):
        cv2.imwrite(path, image)
        logger.info(f"Output saved to {path}")

    def show_output(self, image, window_name: str = "Golf Distance"):
        max_width = 1600
        h, w = image.shape[:2]
        if w > max_width:
            scale = max_width / w
            image = cv2.resize(image, (int(w * scale), int(h * scale)))
        cv2.imshow(window_name, image)
