"""Configuration constants for the Golf Flag Distance Measurement app."""

# ============================================================================
# Golf Flag Detection Parameters
# ============================================================================

# Standard golf flag dimensions (used for reference-based distance estimation)
GOLF_FLAG_HEIGHT_METERS = 2.13  # 7 feet - standard USGA flagstick height
GOLF_FLAG_WIDTH_METERS = 0.48  # ~19 inches - typical flag width

# Color ranges for flag detection (HSV color space)
# Common flag colors: red, white, yellow
FLAG_COLOR_RANGES = {
    "red_lower": {"h": (0, 10), "s": (100, 255), "v": (100, 255)},
    "red_upper": {"h": (160, 180), "s": (100, 255), "v": (100, 255)},
    "yellow": {"h": (20, 35), "s": (100, 255), "v": (100, 255)},
    "white": {"h": (0, 180), "s": (0, 30), "v": (200, 255)},
}

# Minimum contour area for flag detection (pixels)
MIN_FLAG_AREA = 100
MAX_FLAG_AREA = 50000

# Flag aspect ratio constraints (height/width)
MIN_FLAG_ASPECT_RATIO = 1.5
MAX_FLAG_ASPECT_RATIO = 15.0

# ============================================================================
# Ray-Ban Meta Camera Parameters
# ============================================================================

# RBM camera intrinsics (approximate - calibrate for your specific device)
RBM_CAMERA = {
    "focal_length_px": 1200,  # Approximate focal length in pixels
    "sensor_width_px": 4032,  # Photo resolution width
    "sensor_height_px": 3024,  # Photo resolution height
    "hfov_degrees": 66,  # Horizontal field of view
    "vfov_degrees": 52,  # Vertical field of view
}

# Livestream resolution (lower for real-time processing)
RBM_STREAM = {
    "width": 1280,
    "height": 720,
    "fps": 30,
}

# ============================================================================
# Depth Estimation Parameters
# ============================================================================

# Model selection: "midas" (open-source) or "metadepth_v2" (Meta internal)
DEPTH_MODEL = "midas"

# MiDaS model variants (from lightest to heaviest)
# "MiDaS_small" - fastest, least accurate
# "DPT_Hybrid" - balanced
# "DPT_Large" - most accurate, slowest
MIDAS_MODEL_TYPE = "DPT_Large"

# MetaDepth v2 model path (Meta internal)
METADEPTH_V2_CHECKPOINT = "models/metadepth_v2/pointmap_large.pth"

# Depth estimation input resolution
DEPTH_INPUT_SIZE = 518  # MetaDepth v2 default

# ============================================================================
# Distance Calculation Parameters
# ============================================================================

# Maximum reasonable distance to a golf flag (meters)
MAX_DISTANCE_METERS = 550  # ~600 yards - longest par 5s

# Minimum distance threshold (meters)
MIN_DISTANCE_METERS = 1.0

# Distance smoothing (for real-time mode)
DISTANCE_SMOOTHING_WINDOW = 5  # Number of frames to average

# Unit conversion
METERS_TO_YARDS = 1.09361

# Output unit: "yards" or "meters"
OUTPUT_UNIT = "yards"

# ============================================================================
# Output Parameters
# ============================================================================

# ============================================================================
# Server Parameters (FastAPI / DAT Integration)
# ============================================================================

SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000
SERVER_WORKERS = 1

# Voice output
VOICE_ENABLED = True
VOICE_RATE = 150  # Words per minute

# Visual output
SHOW_DEPTH_MAP = True
SHOW_DETECTION_OVERLAY = True
ANNOTATION_FONT_SCALE = 1.2
ANNOTATION_COLOR = (0, 255, 0)  # Green in BGR
ANNOTATION_THICKNESS = 2
