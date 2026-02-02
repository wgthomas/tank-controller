"""
WASD Keyboard Control for ELRS Tank

Controls:
  W / Up    = Forward
  S / Down  = Reverse
  A / Left  = Turn left
  D / Right = Turn right
  Q / E     = Pivot left / right (spin in place)
  Space     = Stop
  +/-       = Increase/decrease speed
  Esc       = Quit

Requires: pyserial, pynput
  pip install pyserial pynput
"""

import sys
import time
import argparse
import threading
from pynput import keyboard

from crsf_tank import TankController


class KeyboardDriver:
    def __init__(self, controller: TankController, speed: float = 0.5):
        self.controller = controller
        self.speed = speed
        self.speed_step = 0.1
        self.throttle = 0.0
        self.steering = 0.0
        self.running = True
        self._keys = set()
        self._lock = threading.Lock()

    def _update_from_keys(self):
        """Compute throttle/steering from currently pressed keys."""
        throttle = 0.0
        steering = 0.0

        with self._lock:
            keys = set(self._keys)

        # Forward/reverse
        if keyboard.Key.up in keys or keyboard.KeyCode.from_char('w') in keys:
            throttle = self.speed
        if keyboard.Key.down in keys or keyboard.KeyCode.from_char('s') in keys:
            throttle = -self.speed

        # Steering
        if keyboard.Key.left in keys or keyboard.KeyCode.from_char('a') in keys:
            steering = -self.speed
        if keyboard.Key.right in keys or keyboard.KeyCode.from_char('d') in keys:
            steering = self.speed

        # Pivot (spin in place) — Q/E set steering without throttle
        if keyboard.KeyCode.from_char('q') in keys:
            steering = -self.speed
            if throttle == 0:
                # Pivot: left motor reverse, right motor forward
                self.controller.drive_raw(-self.speed, self.speed)
                return
        if keyboard.KeyCode.from_char('e') in keys:
            steering = self.speed
            if throttle == 0:
                self.controller.drive_raw(self.speed, -self.speed)
                return

        self.throttle = throttle
        self.steering = steering
        self.controller.drive(throttle, steering)

    def on_press(self, key):
        with self._lock:
            self._keys.add(key)

        # Speed control
        try:
            if hasattr(key, 'char'):
                if key.char == '+' or key.char == '=':
                    self.speed = min(1.0, self.speed + self.speed_step)
                    print(f"\rSpeed: {self.speed:.0%}    ", end="", flush=True)
                elif key.char == '-':
                    self.speed = max(0.1, self.speed - self.speed_step)
                    print(f"\rSpeed: {self.speed:.0%}    ", end="", flush=True)
        except AttributeError:
            pass

        # Stop
        if key == keyboard.Key.space:
            with self._lock:
                self._keys.clear()
            self.controller.stop()
            self.controller.send()
            self.throttle = 0.0
            self.steering = 0.0

        # Quit
        if key == keyboard.Key.esc:
            self.running = False
            return False

    def on_release(self, key):
        with self._lock:
            self._keys.discard(key)

    def run(self):
        """Main loop: read keys, send CRSF frames at the controller's frame rate."""
        listener = keyboard.Listener(
            on_press=self.on_press,
            on_release=self.on_release,
        )
        listener.start()

        print("Tank Keyboard Control")
        print("---------------------")
        print("W/Up=Fwd  S/Down=Rev  A/Left=Left  D/Right=Right")
        print("Q=Pivot Left  E=Pivot Right  Space=Stop  Esc=Quit")
        print(f"Speed: {self.speed:.0%}  (+/- to adjust)")
        print()

        try:
            while self.running:
                self._update_from_keys()
                print(
                    f"\rThrottle: {self.throttle:+.2f}  "
                    f"Steering: {self.steering:+.2f}  "
                    f"Speed: {self.speed:.0%}   ",
                    end="",
                    flush=True,
                )
                time.sleep(self.controller.frame_interval)
        except KeyboardInterrupt:
            pass
        finally:
            self.controller.stop()
            self.controller.send()
            listener.stop()
            print("\nStopped.")


def main():
    parser = argparse.ArgumentParser(description="WASD keyboard control for ELRS tank")
    parser.add_argument("port", help="Serial port (e.g. COM3, /dev/ttyUSB0)")
    parser.add_argument("--baud", type=int, default=420000, help="Baud rate (default: 420000)")
    parser.add_argument("--speed", type=float, default=0.5, help="Initial speed 0.0-1.0 (default: 0.5)")
    parser.add_argument("--rate", type=int, default=50, help="Frame rate in Hz (default: 50)")
    parser.add_argument("--dry-run", action="store_true", help="Run without serial (print frames)")
    args = parser.parse_args()

    if args.dry_run:
        # Dry-run mode: no serial connection, just show what would be sent
        controller = TankController(args.port, args.baud, args.rate)
        # Monkey-patch to skip serial
        controller.connect = lambda: None
        controller.disconnect = lambda: None
        controller._send_frame = lambda: None
        driver = KeyboardDriver(controller, speed=args.speed)
        driver.run()
    else:
        with TankController(args.port, args.baud, args.rate) as controller:
            driver = KeyboardDriver(controller, speed=args.speed)
            driver.run()


if __name__ == "__main__":
    main()
