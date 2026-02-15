"""MetaDepth v2 depth estimation backend (Meta internal).

MetaDepth v2 is a family of monocular geometry estimation models that
produce METRIC depth from a single image — actual real-world distances
in meters. This is the preferred backend for golf distance measurement.

Access:
- Request via: https://forms.gle/xZdRRarTxi23Kaqc8
- Checkpoints in manifold: mono_mld_release bucket
- Bento notebooks: N8534227 (depth), N8534241 (normals)
"""

import logging
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from golf_distance_rbm.depth.depth_estimator import DepthEstimator

logger = logging.getLogger(__name__)


class MetaDepthV2Backend(DepthEstimator):
    """MetaDepth v2 metric monocular depth estimation.

    Produces metric depth maps with values in meters directly.
    No calibration needed — the model outputs absolute distances.
    """

    def __init__(self, checkpoint_path: str):
        self._checkpoint_path = checkpoint_path
        self._model = None
        self._device = None
        self._loaded = False
        self._input_size = 518

    def _load_model(self):
        if self._loaded:
            return

        import torch

        checkpoint = Path(self._checkpoint_path)
        if not checkpoint.exists():
            raise FileNotFoundError(
                f"MetaDepth v2 checkpoint not found: {self._checkpoint_path}\n"
                f"Request access at: https://forms.gle/xZdRRarTxi23Kaqc8\n"
                f"Download from manifold: mono_mld_release bucket\n"
                f"Or use --depth-model midas as a fallback."
            )

        logger.info(f"Loading MetaDepth v2 from {self._checkpoint_path}...")
        self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        if not torch.cuda.is_available():
            logger.warning(
                "CUDA not available. MetaDepth v2 will run slowly on CPU. "
                "GPU (A100/V100) strongly recommended."
            )

        try:
            self._model = self._load_metadepth_model(checkpoint)
            self._model.to(self._device)
            self._model.eval()
            self._loaded = True
            logger.info("MetaDepth v2 loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load MetaDepth v2: {e}")
            raise

    def _load_metadepth_model(self, checkpoint_path: Path):
        try:
            from on_device_ai.metadepth.models import MetaDepthV2  # type: ignore

            model = MetaDepthV2.from_pretrained(str(checkpoint_path))
            logger.info("Loaded MetaDepth v2 via Meta internal package")
            return model
        except ImportError:
            pass

        try:
            import torch

            checkpoint = torch.load(
                str(checkpoint_path), map_location="cpu", weights_only=False
            )

            if "model" in checkpoint:
                model = checkpoint["model"]
            elif "state_dict" in checkpoint:
                model_config = checkpoint.get("config", {})
                model = self._build_model_from_config(model_config)
                model.load_state_dict(checkpoint["state_dict"])
            else:
                raise ValueError(
                    "Checkpoint format not recognized. Expected 'model' or "
                    "'state_dict' key."
                )

            return model
        except Exception as e:
            raise RuntimeError(
                f"Could not load MetaDepth v2 checkpoint: {e}\n"
                f"Try the Bento notebook N8534227 to verify your checkpoint works."
            )

    def _build_model_from_config(self, model_config: dict):
        try:
            from on_device_ai.metadepth.models import build_model  # type: ignore

            return build_model(model_config)
        except ImportError:
            raise ImportError(
                "Cannot reconstruct MetaDepth v2 model architecture. "
                "Use the Meta-internal package from "
                "fbsource/fbcode/on_device_ai/metadepth/"
            )

    def _preprocess(self, image: np.ndarray):
        import torch

        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(
            rgb, (self._input_size, self._input_size), interpolation=cv2.INTER_LINEAR
        )

        tensor = torch.from_numpy(resized).float() / 255.0
        mean = torch.tensor([0.485, 0.456, 0.406])
        std = torch.tensor([0.229, 0.224, 0.225])
        tensor = (tensor - mean) / std

        tensor = tensor.permute(2, 0, 1).unsqueeze(0)
        return tensor

    def estimate(self, image: np.ndarray) -> Optional[np.ndarray]:
        import torch

        self._load_model()

        try:
            h, w = image.shape[:2]
            input_tensor = self._preprocess(image).to(self._device)

            with torch.no_grad():
                output = self._model(input_tensor)

                if isinstance(output, dict):
                    if "depth" in output:
                        depth = output["depth"]
                    elif "pointmap" in output:
                        depth = output["pointmap"][:, 2:3, :, :]
                    else:
                        depth = list(output.values())[0]
                elif isinstance(output, (list, tuple)):
                    depth = output[0]
                else:
                    depth = output

                if depth.dim() == 4:
                    depth = depth.squeeze(0).squeeze(0)
                elif depth.dim() == 3:
                    depth = depth.squeeze(0)

                depth = torch.nn.functional.interpolate(
                    depth.unsqueeze(0).unsqueeze(0),
                    size=(h, w),
                    mode="bicubic",
                    align_corners=False,
                ).squeeze()

            depth_map = depth.cpu().numpy()
            depth_map = np.clip(depth_map, 0, 600)

            return depth_map

        except Exception as e:
            logger.error(f"MetaDepth v2 estimation failed: {e}")
            return None

    def is_metric(self) -> bool:
        return True

    @property
    def name(self) -> str:
        return "MetaDepth v2 (Metric)"
