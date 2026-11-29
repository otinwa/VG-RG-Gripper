#!/usr/bin/env python3

import time
import logging
import argparse

from onrobot import RG, VG, SD

BUSY_POLL_INTERVAL = 0.5  # seconds
BUSY_TIMEOUT = 30.0       # seconds


def wait_until_not_busy(rg):
    """Polls the busy flag until the gripper finishes its motion or times out."""
    elapsed = 0.0
    while rg.is_busy():
        time.sleep(BUSY_POLL_INTERVAL)
        elapsed += BUSY_POLL_INTERVAL
        if elapsed >= BUSY_TIMEOUT:
            print("Timeout waiting for gripper to finish.")
            break


def run_rg_demo(gripper, ip, port):
    """Runs gripper open-close demonstration once."""
    rg = RG(gripper, ip, port)
    try:
        if rg.is_busy():
            print("Gripper is busy; skipping demo.")
            return
        print("Current hand opening width: {} mm".format(
            rg.get_width_with_offset()))

        rg.open_gripper()
        wait_until_not_busy(rg)
        rg.close_gripper()
        wait_until_not_busy(rg)
        rg.move_gripper(800)
        wait_until_not_busy(rg)
    finally:
        rg.close_connection()


def run_vg_demo(ip, port):
    """Runs pump on/off demonstration once."""
    vg = VG(ip, port)

    vg.vacuum_on(sleep_sec=5.0)
    vg.release_vacuum()
    vg.vacuum_on_channelA(sleep_sec=5.0)
    vg.release_vacuum_channelA()
    vg.vacuum_on_channelB(sleep_sec=5.0)
    vg.release_vacuum_channelB()

    vg.close_connection()


def run_sd_demo(sd_id, bit_extender, ip_address):
    """Runs shank moving demonstration once."""
    sd = SD(bit_extender, ip_address)

    if sd.isconn(sd_id):  # connected
        while sd.isBusy(sd_id) is True:
            pass
        print("Shank pose:", str(sd.get_shank_pos(sd_id)) + "mm")

        while sd.isBusy(sd_id) is True:
            pass
        sd.move_shank(t_index=sd_id, shank_pos=10+bit_extender, f_wait=True)

        while sd.isBusy(sd_id) is True:
            pass
        sd.move_shank(t_index=sd_id, shank_pos=30+bit_extender, f_wait=True)


def get_options():
    """Returns user-specific options."""
    parser = argparse.ArgumentParser(
        description='Runs a demo for an OnRobot device.')
    devices = parser.add_subparsers(
        dest='device', required=True, metavar='{rg,vg,sd}',
        help='device type')

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        '--ip', dest='ip', type=str, default="192.168.1.1",
        help='set ip address')
    port = argparse.ArgumentParser(add_help=False)
    port.add_argument(
        '--port', dest='port', type=int, default=502,
        help='set port number')

    rg = devices.add_parser(
        'rg', parents=[common, port], help='RG2 / RG6 gripper')
    rg.add_argument(
        '--gripper', dest='gripper', type=str,
        default="rg6", choices=['rg2', 'rg6'],
        help='set gripper type, rg2 or rg6')

    devices.add_parser(
        'vg', parents=[common, port], help='VG10 / VGC10 vacuum gripper')

    sd = devices.add_parser(
        'sd', parents=[common], help='screwdriver')
    sd.add_argument(
        '--id', dest='id', type=int, default=0,
        help='set screw driver id')
    sd.add_argument(
        '--bit_ext', dest='bit_ext', type=int,
        default=100, choices=[0, 50, 100],
        help='set bit extender type, 0, 50, or 100')
    return parser.parse_args()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = get_options()
    if args.device == 'rg':
        run_rg_demo(args.gripper, args.ip, args.port)
    elif args.device == 'vg':
        run_vg_demo(args.ip, args.port)
    elif args.device == 'sd':
        run_sd_demo(args.id, args.bit_ext, args.ip)
