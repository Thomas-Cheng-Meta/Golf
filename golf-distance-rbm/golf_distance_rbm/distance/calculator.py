"""Distance calculation from depth map and flag detection results.

Two calculation methods:
1. Metric depth (MetaDepth v2): Read distance directly from depth map at flag location.
2. Reference-based (MiDaS): Use known flagstick height (2.13m / 7ft USGA standard)
   and apparent pixel height to estimate distance via pinhole camera model.
"""

import logging
from collections import deque
from dataclasses import dataclass
from typing import Optional

import numpy as np

from golf_distance_rbm import config
from golf_distance_rbm.detection.flag_detector import FlagDetection

logger = logging.getLogger(__name__)


@dataclass
class DistanceResult:
    """Result of distance calculation to the golf flag."""

    distance_meters: float
    distance_yards: float
    confidence: float
    method: str
    raw_depth_value: float = 0.0
    details: str = ""


class DistanceCalculator:
    """Calculates real-world distance to the golf flag.

    Combines depth estimation output with flag detection results to produce
    an estimated distance. Supports both metric depth (MetaDepth v2) and
    reference-based calibration (MiDaS).
    """

    def __init__(
        self,
        focal_length_px: float = config.RBM_CAMERA["focal_length_px"],
        smoothing_window: int = config.DISTANCE_SMOOTHING_WINDOW,
    ):
        self._focal_length = focal_length_px
        self._history: deque = deque(maxlen=smoothing_window)
        self._flag_real_height = config.GOLF_FLAG_HEIGHT_METERS

    def calculate(
        self,
        depth_map: np.ndarray,
        detection: FlagDetection,
        is_metric_depth: bool,
    ) -> DistanceResult:
        if not detection.found:
            return DistanceResult(
                distance_meters=0, distance_yards=0, confidence=0,
                method="none", details="No flag detected — cannot calculate distance.",
            )

        if is_metric_depth:
            result = self._from_metric_depth(depth_map, detection)
        else:
            result = self._from_reference_height(depth_map, detection)

        if result.confidence > 0.1:
            self._history.append(result)

        if len(self._history) > 1:
            return self._smooth_results()

        return result

    def _from_metric_depth(self, depth_map, detection) -> DistanceResult:
        h, w = depth_map.shape
        sample_points = self._get_sample_points(detection, w, h)

        depths = []
        for px, py in sample_points:
            if 0 <= py < h and 0 <= px < w:
                d = depth_map[py, px]
                if d > 0 and d < config.MAX_DISTANCE_METERS:
                    depths.append(d)

        if not depths:
            return DistanceResult(
                distance_meters=0, distance_yards=0, confidence=0,
                method="metric_depth",
                details="Could not sample valid depth at flag location.",
            )

        distance_m = float(np.median(depths))
        distance_yd = distance_m * config.METERS_TO_YARDS

        if len(depths) > 1:
            std = float(np.std(depths))
            consistency = max(0, 1.0 - std / max(distance_m, 1.0))
        else:
            consistency = 0.5

        confidence = min(detection.confidence * consistency, 1.0)

        return DistanceResult(
            distance_meters=round(distance_m, 1),
            distance_yards=round(distance_yd, 1),
            confidence=round(confidence, 2),
            method="metric_depth",
            raw_depth_value=distance_m,
            details=(
                f"MetaDepth v2 metric reading: {distance_m:.1f}m "
                f"(sampled {len(depths)} points, std={np.std(depths):.2f}m)"
            ),
        )

    def _from_reference_height(self, depth_map, detection) -> DistanceResult:
        if detection.height_pixels < 5:
            return DistanceResult(
                distance_meters=0, distance_yards=0, confidence=0,
                method="reference_height",
                details="Flag too small in image for reliable measurement.",
            )

        pixel_height = detection.height_pixels

        if detection.base_y > detection.tip_y:
            full_stick_height_px = detection.base_y - detection.tip_y
        else:
            full_stick_height_px = pixel_height

        distance_pinhole = (
            self._flag_real_height * self._focal_length / max(full_stick_height_px, 1)
        )

        h, w = depth_map.shape
        flag_depth_val = self._sample_depth_at_flag(depth_map, detection, w, h)

        if flag_depth_val is not None and flag_depth_val > 0.01:
            depth_distance = 1.0 / max(flag_depth_val, 0.001) * 10
            distance_m = distance_pinhole * 0.7 + depth_distance * 0.3
        else:
            distance_m = distance_pinhole

        distance_m = np.clip(distance_m, config.MIN_DISTANCE_METERS, config.MAX_DISTANCE_METERS)
        distance_yd = distance_m * config.METERS_TO_YARDS

        confidence = min(detection.confidence * 0.7, 0.85)

        return DistanceResult(
            distance_meters=round(float(distance_m), 1),
            distance_yards=round(float(distance_yd), 1),
            confidence=round(confidence, 2),
            method="reference_height",
            raw_depth_value=float(flag_depth_val) if flag_depth_val else 0,
            details=(
                f"Pinhole estimate: {distance_pinhole:.1f}m | "
                f"Flagstick: {full_stick_height_px:.0f}px → "
                f"{self._flag_real_height}m real | "
                f"Blended: {distance_m:.1f}m"
            ),
        )

    def _get_sample_points(self, detection, img_w, img_h) -> list:
        points = [(detection.base_x, detection.base_y),
                   (detection.center_x, detection.center_y)]
        for dx, dy in [(-5, 0), (5, 0), (0, -5), (0, 5)]:
            px = int(np.clip(detection.base_x + dx, 0, img_w - 1))
            py = int(np.clip(detection.base_y + dy, 0, img_h - 1))
            points.append((px, py))
        return points

    def _sample_depth_at_flag(self, depth_map, detection, img_w, img_h) -> Optional[float]:
        cx = np.clip(detection.center_x, 0, img_w - 1)
        cy = np.clip(detection.center_y, 0, img_h - 1)
        ps = 5
        patch = depth_map[max(0, cy - ps):min(img_h, cy + ps + 1),
                          max(0, cx - ps):min(img_w, cx + ps + 1)]
        if patch.size == 0:
            return None
        return float(np.median(patch))

    def _smooth_results(self) -> DistanceResult:
        total_weight = 0
        weighted_dist_m = 0
        weighted_dist_yd = 0

        for result in self._history:
            w = result.confidence
            weighted_dist_m += result.distance_meters * w
            weighted_dist_yd += result.distance_yards * w
            total_weight += w

        if total_weight == 0:
            return self._history[-1]

        avg_m = weighted_dist_m / total_weight
        avg_yd = weighted_dist_yd / total_weight
        avg_conf = total_weight / len(self._history)

        return DistanceResult(
            distance_meters=round(avg_m, 1),
            distance_yards=round(avg_yd, 1),
            confidence=round(avg_conf, 2),
            method=f"smoothed ({len(self._history)} frames)",
            details=f"Smoothed over {len(self._history)} recent readings.",
        )

    def reset_history(self):
        self._history.clear()
