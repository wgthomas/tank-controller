"""
Vision Model Stub for ELRS Tank

Captures webcam frames, runs them through a vision model (stub),
and drives the tank based on predicted throttle/steering.

Replace the VisionModel class with your actual model to get real
autonomous driving.

Requires: pyserial, opencv-python
  pip install pyserial opencv-python
"""

import sys
import time
import argparse
import cv2
import numpy as np

from crsf_tank import TankController


class VisionModel:
    """Stub vision model. Replace with your actual model.

    The predict() method receives a BGR frame from OpenCV and should
    return (throttle, steering) where both are floats from -1.0 to 1.0.
    """

    def __init__(self):
        # Load your model here
        # self.model = torch.load("tank_driver.pt")
        pass

    def predict(self, frame: np.ndarray) -> tuple[float, float]:
        """Predict throttle and steering from a camera frame.

        Args:
            frame: BGR image from OpenCV (numpy array, shape HxWx3).

        Returns:
            (throttle, steering) tuple, each -1.0 to 1.0.
        """
        # --- STUB: replace with your model inference ---
        # Example: drive forward slowly, no steering
        throttle = 0.0
        steering = 0.0
        # -----------------------------------------------
        return throttle, steering


def run_vision(controller: TankController, camera_id: int = 0, show_video: bool = True):
    model = VisionModel()
    cap = cv2.VideoCapture(camera_id)

    if not cap.isOpened():
        print(f"Cannot open camera {camera_id}")
        return

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Camera {camera_id}: {width}x{height}")
    print("Press 'q' to quit, 's' to toggle drive (starts paused)")
    print()

    driving_enabled = False
    frame_count = 0
    start_time = time.time()

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Camera read failed")
                break

            throttle, steering = model.predict(frame)
            frame_count += 1

            if driving_enabled:
                controller.drive(throttle, steering)
            else:
                controller.stop()
                controller.send()

            # FPS calculation
            elapsed = time.time() - start_time
            fps = frame_count / elapsed if elapsed > 0 else 0

            status = "DRIVING" if driving_enabled else "PAUSED"
            print(
                f"\r[{status}] Throttle: {throttle:+.2f}  "
                f"Steering: {steering:+.2f}  "
                f"FPS: {fps:.1f}   ",
                end="",
                flush=True,
            )

            if show_video:
                # Draw HUD on frame
                color = (0, 255, 0) if driving_enabled else (0, 0, 255)
                cv2.putText(frame, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
                cv2.putText(
                    frame,
                    f"T:{throttle:+.2f} S:{steering:+.2f}",
                    (10, 70),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2,
                )

                # Draw steering indicator
                cx, cy = width // 2, height - 40
                sx = int(cx + steering * (width // 4))
                sy = int(cy - throttle * 30)
                cv2.circle(frame, (cx, cy), 5, (128, 128, 128), -1)
                cv2.circle(frame, (sx, sy), 8, color, -1)
                cv2.line(frame, (cx, cy), (sx, sy), color, 2)

                cv2.imshow("Tank Vision", frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('s'):
                    driving_enabled = not driving_enabled
                    if not driving_enabled:
                        controller.stop()
                        controller.send()
            else:
                time.sleep(controller.frame_interval)

    except KeyboardInterrupt:
        pass
    finally:
        controller.stop()
        controller.send()
        cap.release()
        if show_video:
            cv2.destroyAllWindows()
        print("\nStopped.")


def main():
    parser = argparse.ArgumentParser(description="Vision-driven ELRS tank control")
    parser.add_argument("port", nargs="?", help="Serial port (e.g. COM3)")
    parser.add_argument("--baud", type=int, default=420000, help="Baud rate (default: 420000)")
    parser.add_argument("--rate", type=int, default=50, help="Frame rate in Hz (default: 50)")
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default: 0)")
    parser.add_argument("--no-video", action="store_true", help="Disable video display")
    parser.add_argument("--dry-run", action="store_true", help="Run without serial connection")
    args = parser.parse_args()

    if not args.port and not args.dry_run:
        parser.error("Serial port required (or use --dry-run)")

    port = args.port or "NONE"
    controller = TankController(port, args.baud, args.rate)

    if args.dry_run:
        controller.connect = lambda: None
        controller.disconnect = lambda: None
        controller._send_frame = lambda: None
        run_vision(controller, args.camera, not args.no_video)
    else:
        with controller:
            run_vision(controller, args.camera, not args.no_video)


if __name__ == "__main__":
    main()
