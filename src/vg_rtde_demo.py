"""Apply vacuum, follow the UR waypoints, and release at the final pose."""

import argparse
import logging

from onrobot import VG
from rtde_control import RTDEControlInterface


WAYPOINTS = (
    [0.4, 0.2, 0.3, 0.0, 3.14, 0.0],
    [0.5, 0.2, 0.3, 0.0, 3.14, 0.0],
    [0.5, 0.0, 0.3, 0.0, 3.14, 0.0],
    [0.4, 0.0, 0.3, 0.0, 3.14, 0.0],
)


def run_demo(robot_ip, vg_ip, vg_port, min_vacuum):
    robot = RTDEControlInterface(robot_ip)
    try:
        vg = VG(vg_ip, vg_port)
        try:
            vg.vacuum_on(sleep_sec=2.0)
            vacuum_a = vg.get_channelA_vacuum()
            vacuum_b = vg.get_channelB_vacuum()
            if min(vacuum_a, vacuum_b) < min_vacuum:
                raise RuntimeError(
                    f"Vacuum below {min_vacuum} (A={vacuum_a}, B={vacuum_b}). "
                    "Check the gripper before continuing."
                )

            for pose in WAYPOINTS:
                if not robot.moveL(pose, 0.1, 0.1):
                    raise RuntimeError(f"Robot failed to reach waypoint {pose}")

            vg.release_vacuum()
        finally:
            vg.close_connection()
    finally:
        try:
            robot.stopScript()
        finally:
            robot.disconnect()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--robot-ip", default="192.168.77.2")
    parser.add_argument("--vg-ip", required=True, help="OnRobot Compute Box IP")
    parser.add_argument("--vg-port", type=int, default=502)
    parser.add_argument(
        "--min-vacuum", type=int, required=True,
        help="Minimum vacuum on each channel in per mille (500 means 50%%)",
    )
    args = parser.parse_args()
    if not 1 <= args.min_vacuum <= 1000:
        parser.error("--min-vacuum must be between 1 and 1000")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    run_demo(args.robot_ip, args.vg_ip, args.vg_port, args.min_vacuum)


if __name__ == "__main__":
    main()
