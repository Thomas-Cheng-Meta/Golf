"""MiDaS depth estimation backend (open-source).

MiDaS produces relative (inverse) depth maps — not metric depth.
To get approximate real-world distances, we use the known height of
the golf flagstick as a calibration reference.
"""

import logging
from typing import Optional

import cv2
import numpy as np

from golf_distance_rbm.depth.depth_estimator import DepthEstimator

logger = logging.getLogger(__name__)


class MiDaSBackend(DepthEstimator):
    """MiDaS monocular depth estimation.

    Produces relative inverse depth maps. Higher values = closer to camera.
    The output is NOT metric — it requires calibration using a known-size
    reference (like the golf flagstick) to convert to real-world distances.
    """

    def __init__(self, model_type: str = "DPT_Large"):
        self._model_type = model_type
        self._model = None
        self._transform = None
        self._device = None
        self._loaded = False

    def _load_model(self):
        if self._loaded:
            return

        import torch

        logger.info(f"Loading MiDaS model: {self._model_type}...")
        self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        logger.info(f"Using device: {self._device}")

        try:
            self._model = torch.hub.load(
                "intel-isl/MiDaS", self._model_type, trust_repo=True
            )
            self._model.to(self._device)
            self._model.eval()

            midas_transforms = torch.hub.load(
                "intel-isl/MiDaS", "transforms", trust_repo=True
            )

            if self._model_type in ("DPT_Large", "DPT_Hybrid"):
                self._transform = midas_transforms.dpt_transform
            else:
                self._transform = midas_transforms.small_transform

            self._loaded = True
            logger.info(f"MiDaS {self._model_type} loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load MiDaS model: {e}")
            raise

    def estimate(self, image: np.ndarray) -> Optional[np.ndarray]:
        import torch

        self._load_model()

        try:
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            input_batch = self._transform(rgb).to(self._device)

            with torch.no_grad():
                prediction = self._model(input_batch)
                prediction = torch.nn.functional.interpolate(
                    prediction.unsqueeze(1),
                    size=image.shape[:2],
                    mode="bicubic",
                    align_corners=False,
                ).squeeze()

            depth_map = prediction.cpu().numpy()

            depth_map = depth_map - depth_map.min()
            if depth_map.max() > 0:
                depth_map = depth_map / depth_map.max()

            return depth_map

        except Exception as e:
            logger.error(f"MiDaS depth estimation failed: {e}")
            return None

    def is_metric(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return f"MiDaS ({self._model_type})"
