"""Golf Flag Distance Measurement — Ray-Ban Meta App

Main entry point that orchestrates the full pipeline:
  Capture → Detect Flag → Estimate Depth → Calculate Distance → Output

Usage:
    # After installing the package (pip install -e .):
    golf-distance --simulate
    golf-distance --image photo.jpg
    golf-distance --live --glasses-ip 192.168.1.100

    # Or run directly:
    python -m golf_distance_rbm.main --simulate
"""

import argparse
import logging
import time

import cv2

from golf_distance_rbm import config
from golf_distance_rbm.capture.rbm_capture import RBMCapture, GlassesConfig, CaptureResult
from golf_distance_rbm.capture.file_capture import FileCapture
from golf_distance_rbm.detection.flag_detector import FlagDetector
from golf_distance_rbm.depth.depth_estimator import create_depth_estimator
from golf_distance_rbm.distance.calculator import DistanceCalculator, DistanceResult
from golf_distance_rbm.output.voice_output import VoiceOutput
from golf_distance_rbm.output.visual_output import VisualOutput

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("golf_distance")


class GolfDistanceApp:
    """Main application that connects all pipeline components.

    Pipeline flow:
    1. Capture image (from glasses, file, or simulated)
    2. Detect the golf flag in the image
    3. Estimate depth for the entire scene
    4. Calculate real-world distance to the flag
    5. Output results (voice + visual)
    """

    def __init__(self, args: argparse.Namespace):
        self.args = args

        logger.info("Initializing Golf Distance Measurement App...")
        logger.info(f"Depth model: {args.depth_model}")

        self.flag_detector = FlagDetector(
            use_yolo=args.use_yolo,
            yolo_model_path=args.yolo_model,
        )

        self.depth_estimator = create_depth_estimator(args.depth_model)
        logger.info(f"Depth backend: {self.depth_estimator.name}")

        self.distance_calculator = DistanceCalculator()
        self.voice_output = VoiceOutput(enabled=not args.no_voice)
        self.visual_output = VisualOutput()

        self.rbm_capture = None
        self.file_capture = FileCapture()

    def run(self):
        if self.args.image:
            self._run_single_image(self.args.image)
        elif self.args.simulate:
            self._run_simulated()
        elif self.args.live:
            self._run_live()
        elif self.args.webcam:
            self._run_webcam()
        else:
            logger.info("No input specified. Running in simulated mode...")
            self._run_simulated()

    def _run_single_image(self, image_path: str):
        logger.info(f"Processing image: {image_path}")

        capture = self.file_capture.load_image(image_path)
        if capture is None:
            logger.error(f"Failed to load image: {image_path}")
            return

        result = self._process_frame(capture)
        self._display_result(capture, result)

        logger.info("Press any key to exit...")
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    def _run_simulated(self):
        logger.info("Running in simulated mode...")

        rbm = RBMCapture()
        capture = rbm.capture_photo()
        if capture is None:
            logger.error("Failed to generate simulated image")
            return

        result = self._process_frame(capture)
        self._display_result(capture, result)

        logger.info("Press any key to exit...")
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    def _run_live(self):
        glasses_config = GlassesConfig(ip_address=self.args.glasses_ip)
        self.rbm_capture = RBMCapture(config=glasses_config)

        if not self.rbm_capture.connect():
            logger.warning(
                "Could not connect to glasses. "
                "Falling back to simulated livestream."
            )

        logger.info("Starting live capture. Press 'q' to quit, 's' to snapshot.")

        def on_frame(capture: CaptureResult):
            result = self._process_frame(capture)
            output_img = self.visual_output.create_output(
                capture.image, result.get("depth_map"),
                result["detection"], result["distance"],
            )
            self.visual_output.show_output(output_img)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                self.rbm_capture.stop_livestream()
            elif key == ord("s"):
                self._save_snapshot(capture, result)
                self.voice_output.speak_distance(result["distance"])

        self.rbm_capture.start_livestream(on_frame)

        try:
            while True:
                time.sleep(0.1)
        except KeyboardInterrupt:
            pass
        finally:
            self.rbm_capture.disconnect()
            cv2.destroyAllWindows()

    def _run_webcam(self):
        logger.info("Starting webcam capture. Press 'q' to quit.")

        while True:
            capture = self.file_capture.capture_webcam(self.args.webcam_id)
            if capture is None:
                break

            result = self._process_frame(capture)
            output_img = self.visual_output.create_output(
                capture.image, result.get("depth_map"),
                result["detection"], result["distance"],
            )
            self.visual_output.show_output(output_img)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord("s"):
                self.voice_output.speak_distance(result["distance"])

        self.file_capture.release()
        cv2.destroyAllWindows()

    def _process_frame(self, capture: CaptureResult) -> dict:
        image = capture.image
        t_start = time.time()

        t0 = time.time()
        detection = self.flag_detector.detect(image)
        t_detect = time.time() - t0

        if detection.found:
            logger.info(
                f"Flag detected at ({detection.center_x}, {detection.center_y}) "
                f"confidence={detection.confidence:.2f} method={detection.method} "
                f"[{t_detect*1000:.0f}ms]"
            )
        else:
            logger.info(f"No flag detected [{t_detect*1000:.0f}ms]")

        t0 = time.time()
        try:
            depth_map = self.depth_estimator.estimate(image)
        except ImportError as e:
            logger.warning(f"Depth estimation unavailable: {e}")
            depth_map = None
        t_depth = time.time() - t0
        logger.info(f"Depth estimation: [{t_depth*1000:.0f}ms]")

        distance = DistanceResult(
            distance_meters=0, distance_yards=0, confidence=0,
            method="none", details="Depth estimation failed.",
        )

        if depth_map is not None and detection.found:
            distance = self.distance_calculator.calculate(
                depth_map, detection, self.depth_estimator.is_metric()
            )

        t_total = time.time() - t_start

        logger.info(
            f"Distance: {distance.distance_yards:.0f} yds "
            f"({distance.distance_meters:.0f}m) "
            f"confidence={distance.confidence:.0%} "
            f"[total: {t_total*1000:.0f}ms]"
        )

        return {
            "detection": detection,
            "depth_map": depth_map,
            "distance": distance,
            "timing": {
                "detect_ms": t_detect * 1000,
                "depth_ms": t_depth * 1000,
                "total_ms": t_total * 1000,
            },
        }

    def _display_result(self, capture: CaptureResult, result: dict):
        output_img = self.visual_output.create_output(
            capture.image, result.get("depth_map"),
            result["detection"], result["distance"],
        )
        self.visual_output.show_output(output_img)
        self.voice_output.speak_distance(result["distance"])

        if self.args.output:
            self.visual_output.save_output(output_img, self.args.output)

    def _save_snapshot(self, capture: CaptureResult, result: dict):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        filename = f"golf_distance_{timestamp}.jpg"

        output_img = self.visual_output.create_output(
            capture.image, result.get("depth_map"),
            result["detection"], result["distance"],
        )
        self.visual_output.save_output(output_img, filename)
        logger.info(f"Snapshot saved: {filename}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Golf Flag Distance Measurement using Ray-Ban Meta + AI Depth",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  golf-distance --simulate                              # Simulated image
  golf-distance --image golf_photo.jpg                  # Single image
  golf-distance --image photo.jpg --depth-model metadepth_v2  # MetaDepth v2
  golf-distance --live --glasses-ip 192.168.1.100       # RBM glasses
  golf-distance --webcam                                # Local webcam
        """,
    )

    input_group = parser.add_mutually_exclusive_group()
    input_group.add_argument("--image", type=str, help="Path to a golf course image")
    input_group.add_argument("--simulate", action="store_true",
                              help="Simulated golf course image (no hardware needed)")
    input_group.add_argument("--live", action="store_true",
                              help="Real-time mode with Ray-Ban Meta glasses")
    input_group.add_argument("--webcam", action="store_true",
                              help="Use local webcam for testing")

    parser.add_argument("--glasses-ip", type=str, default="192.168.1.100",
                         help="IP address of Ray-Ban Meta glasses (default: 192.168.1.100)")
    parser.add_argument("--depth-model", type=str, default="midas",
                         choices=["midas", "metadepth_v2"],
                         help="Depth estimation backend (default: midas)")
    parser.add_argument("--use-yolo", action="store_true",
                         help="Use YOLO-based flag detection (requires trained model)")
    parser.add_argument("--yolo-model", type=str, default=None,
                         help="Path to YOLO model weights for flag detection")
    parser.add_argument("--output", "-o", type=str, default=None,
                         help="Save annotated output image to this path")
    parser.add_argument("--no-voice", action="store_true",
                         help="Disable voice output")
    parser.add_argument("--webcam-id", type=int, default=0,
                         help="Webcam device ID (default: 0)")

    return parser.parse_args()


def main():
    args = parse_args()
    app = GolfDistanceApp(args)

    print()
    print("=" * 60)
    print("  Golf Flag Distance -- Ray-Ban Meta + AI Depth")
    print("=" * 60)
    print(f"  Depth model : {args.depth_model}")
    print(f"  Voice output: {'OFF' if args.no_voice else 'ON'}")
    print(f"  Output unit : {config.OUTPUT_UNIT}")
    print("=" * 60)
    print()

    app.run()


if __name__ == "__main__":
    main()
