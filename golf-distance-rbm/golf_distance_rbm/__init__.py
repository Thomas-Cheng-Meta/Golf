"""Golf Flag Distance Measurement — Ray-Ban Meta App.

Measure the distance to the golf flag using Ray-Ban Meta smart glasses
camera combined with AI depth estimation (MetaDepth v2 / MiDaS).

Typical usage::

    from golf_distance_rbm.capture.rbm_capture import RBMCapture
    from golf_distance_rbm.detection.flag_detector import FlagDetector
    from golf_distance_rbm.depth.depth_estimator import create_depth_estimator
    from golf_distance_rbm.distance.calculator import DistanceCalculator

    image = ...  # capture from glasses or load from file
    flag = FlagDetector().detect(image)
    depth = create_depth_estimator().estimate(image)
    result = DistanceCalculator().calculate(depth, flag, is_metric_depth=False)
    print(f"{result.distance_yards} yards")
"""

__version__ = "0.1.0"
__author__ = "Thomas Cheng"
__all__ = ["__version__"]
