"""Depth estimation interface and factory.

Provides a unified interface for monocular depth estimation from a single image.
Supports multiple backends:
- MiDaS (open-source, runs on CPU or GPU)
- MetaDepth v2 (Meta internal, metric depth, requires GPU)
"""

import logging
from abc import ABC, abstractmethod
from typing import Optional

import numpy as np

from golf_distance_rbm import config

logger = logging.getLogger(__name__)


class DepthEstimator(ABC):
    """Abstract base class for depth estimation backends."""

    @abstractmethod
    def estimate(self, image: np.ndarray) -> Optional[np.ndarray]:
        """Estimate depth from a single image.

        Args:
            image: BGR image as numpy array (H, W, 3).

        Returns:
            Depth map as numpy array (H, W) with values in meters.
            None if estimation fails.
        """
        ...

    @abstractmethod
    def is_metric(self) -> bool:
        """Whether this backend produces metric (real-world) depth values."""
        ...

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable backend name."""
        ...


def create_depth_estimator(backend: Optional[str] = None) -> DepthEstimator:
    """Factory function to create the appropriate depth estimation backend.

    Args:
        backend: "midas" or "metadepth_v2". If None, uses config.DEPTH_MODEL.

    Returns:
        Initialized DepthEstimator instance.
    """
    backend = backend or config.DEPTH_MODEL

    if backend == "metadepth_v2":
        from golf_distance_rbm.depth.metadepth_backend import MetaDepthV2Backend

        return MetaDepthV2Backend(config.METADEPTH_V2_CHECKPOINT)
    elif backend == "midas":
        from golf_distance_rbm.depth.midas_backend import MiDaSBackend

        return MiDaSBackend(config.MIDAS_MODEL_TYPE)
    else:
        raise ValueError(
            f"Unknown depth backend: {backend}. "
            f"Supported: 'midas', 'metadepth_v2'"
        )
