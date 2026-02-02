"""
USB Gamepad/Joystick Control for ELRS Tank

Left stick vertical  = throttle (forward/reverse)
Left stick horizontal = steering (left/right)
Right trigger = speed multiplier (0-100%)
Button A (0) = emergency stop
Button B (1) = toggle speed preset (25%, 50%, 75%, 100%)
Start = quit

Requires: pyserial, pygame
  pip install pyserial pygame
"""

import sys
import time
import argparse
import pygame

from crsf_tank import TankController


SPEED_PRESETS = [0.25, 0.5, 0.75, 1.0]
DEADZONE = 0.08


def apply_deadzone(value: float, deadzone: float = DEADZONE) -> float:
    """Apply deadzone and rescale the remaining range."""
    if abs(value) < deadzone:
        return 0.0
    sign = 1.0 if value > 0 else -1.0
    return sign * (abs(value) - deadzone) / (1.0 - deadzone)


def list_joysticks():
    """Print available joysticks and exit."""
    pygame.init()
    pygame.joystick.init()
    count = pygame.joystick.get_count()
    if count == 0:
        print("No joysticks/gamepads detected.")
    else:
        print(f"Found {count} joystick(s):")
        for i in range(count):
            js = pygame.joystick.Joystick(i)
            js.init()
            print(f"  [{i}] {js.get_name()} ({js.get_numaxes()} axes, {js.get_numbuttons()} buttons)")
    pygame.quit()


def run_gamepad(controller: TankController, joystick_id: int = 0, speed: float = 0.5):
    pygame.init()
    pygame.joystick.init()

    count = pygame.joystick.get_count()
    if count == 0:
        print("No joysticks detected. Connect a gamepad and try again.")
        return

    if joystick_id >= count:
        print(f"Joystick {joystick_id} not found. Available: 0-{count - 1}")
        return

    js = pygame.joystick.Joystick(joystick_id)
    js.init()
    print(f"Using: {js.get_name()}")
    print(f"  Axes: {js.get_numaxes()}, Buttons: {js.get_numbuttons()}")
    print()
    print("Left stick = drive   A = stop   B = cycle speed   Start = quit")
    print(f"Speed: {speed:.0%}")
    print()

    speed_idx = SPEED_PRESETS.index(speed) if speed in SPEED_PRESETS else 1
    running = True

    try:
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.JOYBUTTONDOWN:
                    # Button A (0) = emergency stop
                    if event.button == 0:
                        controller.stop()
                        controller.send()
                        print("\r** EMERGENCY STOP **                    ", end="", flush=True)

                    # Button B (1) = cycle speed preset
                    elif event.button == 1:
                        speed_idx = (speed_idx + 1) % len(SPEED_PRESETS)
                        speed = SPEED_PRESETS[speed_idx]
                        print(f"\rSpeed: {speed:.0%}                    ", end="", flush=True)

                    # Start button (7 on Xbox, 9 on some) = quit
                    elif event.button in (7, 9):
                        running = False

            # Read left stick
            # Axis 0 = left stick X (left=-1, right=+1)
            # Axis 1 = left stick Y (up=-1, down=+1)  — inverted for throttle
            if js.get_numaxes() >= 2:
                raw_steering = js.get_axis(0)
                raw_throttle = -js.get_axis(1)  # Invert Y axis

                throttle = apply_deadzone(raw_throttle) * speed
                steering = apply_deadzone(raw_steering) * speed

                controller.drive(throttle, steering)

                print(
                    f"\rThrottle: {throttle:+.2f}  "
                    f"Steering: {steering:+.2f}  "
                    f"Speed: {speed:.0%}   ",
                    end="",
                    flush=True,
                )

            time.sleep(controller.frame_interval)

    except KeyboardInterrupt:
        pass
    finally:
        controller.stop()
        controller.send()
        pygame.quit()
        print("\nStopped.")


def main():
    parser = argparse.ArgumentParser(description="Gamepad control for ELRS tank")
    parser.add_argument("port", nargs="?", help="Serial port (e.g. COM3). Omit with --list.")
    parser.add_argument("--baud", type=int, default=420000, help="Baud rate (default: 420000)")
    parser.add_argument("--speed", type=float, default=0.5, help="Initial speed 0.0-1.0 (default: 0.5)")
    parser.add_argument("--rate", type=int, default=50, help="Frame rate in Hz (default: 50)")
    parser.add_argument("--joystick", type=int, default=0, help="Joystick index (default: 0)")
    parser.add_argument("--list", action="store_true", help="List available joysticks and exit")
    parser.add_argument("--dry-run", action="store_true", help="Run without serial connection")
    args = parser.parse_args()

    if args.list:
        list_joysticks()
        return

    if not args.port and not args.dry_run:
        parser.error("Serial port required (or use --dry-run / --list)")

    port = args.port or "NONE"
    controller = TankController(port, args.baud, args.rate)

    if args.dry_run:
        controller.connect = lambda: None
        controller.disconnect = lambda: None
        controller._send_frame = lambda: None
        run_gamepad(controller, args.joystick, args.speed)
    else:
        with controller:
            run_gamepad(controller, args.joystick, args.speed)


if __name__ == "__main__":
    main()
