#!/usr/bin/env python3
"""Controllers for OnRobot devices connected via the Compute Box.

- RG: RG2 / RG6 grippers (Modbus TCP)
- VG: VG10 / VGC10 vacuum grippers (Modbus TCP)
- SD: Screwdriver (XML-RPC)
"""

import time
import logging
import xmlrpc.client

from pymodbus.client.sync import ModbusTcpClient as ModbusClient

UNIT = 65  # Modbus slave address for OnRobot Compute Box

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Common: Modbus TCP connection shared by RG and VG
# ---------------------------------------------------------------------------

class _ModbusDevice():
    """Modbus TCP connection to a device through the Compute Box."""

    def __init__(self, ip, port):
        self.client = ModbusClient(ip, port=port, timeout=1)
        self.open_connection()

    def open_connection(self):
        """Opens the connection with a gripper."""
        if not self.client.connect():
            raise ConnectionError(
                "Failed to connect to gripper at {}:{}".format(
                    self.client.host, self.client.port))
        log.info("Connected to %s:%s", self.client.host, self.client.port)

    def close_connection(self):
        """Closes the connection with the gripper."""
        self.client.close()
        log.info("Connection closed.")

    def _read_register(self, address):
        """Reads a single holding register and returns its raw value."""
        result = self.client.read_holding_registers(
            address=address, count=1, unit=UNIT)
        if result.isError():
            raise IOError(
                "Failed to read register {}: {}".format(address, result))
        return result.registers[0]


# ---------------------------------------------------------------------------
# RG: RG2 / RG6 grippers
# ---------------------------------------------------------------------------

_GRIPPER_SPECS = {
    'rg2': {'max_width': 1100, 'max_force': 400},
    'rg6': {'max_width': 1600, 'max_force': 1200},
}


class RG(_ModbusDevice):

    def __init__(self, gripper, ip, port):
        if gripper not in _GRIPPER_SPECS:
            raise ValueError(
                "gripper must be 'rg2' or 'rg6', got: {}".format(gripper))
        self.gripper = gripper
        self.max_width = _GRIPPER_SPECS[gripper]['max_width']
        self.max_force = _GRIPPER_SPECS[gripper]['max_force']
        super().__init__(ip, port)

    def get_fingertip_offset(self):
        """Reads the current fingertip offset in 1/10 millimeters.
        Please note that the value is a signed two's complement number.
        """
        value = self._read_register(258)
        if value >= 0x8000:  # convert unsigned 16-bit to signed
            value -= 0x10000
        return value / 10.0

    def get_width(self):
        """Reads current width between gripper fingers in 1/10 millimeters.
        Please note that the width is provided without any fingertip offset,
        as it is measured between the insides of the aluminum fingers.
        """
        return self._read_register(267) / 10.0

    def is_busy(self):
        """Returns True when a motion is ongoing, False otherwise.
        Use this method for polling loops to avoid printing status messages
        on every check.
        """
        return bool(self._read_register(268) & 1)

    def get_status(self):
        """Reads current device status.
        This status field indicates the status of the gripper and its motion.
        It is composed of 7 flags, described in the table below.

        Bit      Name            Description
        0 (LSB): busy            High (1) when a motion is ongoing,
                                  low (0) when not.
                                  The gripper will only accept new commands
                                  when this flag is low.
        1:       grip detected   High (1) when an internal- or
                                  external grip is detected.
        2:       S1 pushed       High (1) when safety switch 1 is pushed.
        3:       S1 trigged      High (1) when safety circuit 1 is activated.
                                  The gripper will not move
                                  while this flag is high;
                                  can only be reset by power cycling.
        4:       S2 pushed       High (1) when safety switch 2 is pushed.
        5:       S2 trigged      High (1) when safety circuit 2 is activated.
                                  The gripper will not move
                                  while this flag is high;
                                  can only be reset by power cycling.
        6:       safety error    High (1) when on power on any of
                                  the safety switch is pushed.
        10-16:   reserved        Not used.
        """
        value = self._read_register(268)

        _messages = [
            "A motion is ongoing so new commands are not accepted.",
            "An internal- or external grip is detected.",
            "Safety switch 1 is pushed.",
            "Safety circuit 1 is activated so it will not move.",
            "Safety switch 2 is pushed.",
            "Safety circuit 2 is activated so it will not move.",
            "Any of the safety switch is pushed.",
        ]

        status_list = [0] * 7
        for i in range(7):
            if (value >> i) & 1:
                print(_messages[i])
                status_list[i] = 1
        return status_list

    def get_width_with_offset(self):
        """Reads current width between gripper fingers in 1/10 millimeters.
        The set fingertip offset is considered.
        """
        return self._read_register(275) / 10.0

    def set_control_mode(self, command):
        """The control field is used to start and stop gripper motion.
        Only one option should be set at a time.
        Please note that the gripper will not start a new motion
        before the one currently being executed is done
        (see busy flag in the Status field).
        The valid flags are:

        1 (0x0001):  grip
                      Start the motion, with the target force and width.
                      Width is calculated without the fingertip offset.
                      Please note that the gripper will ignore this command
                      if the busy flag is set in the status field.
        8 (0x0008):  stop
                      Stop the current motion.
        16 (0x0010): grip_w_offset
                      Same as grip, but width is calculated
                      with the set fingertip offset.
        """
        self.client.write_register(address=2, value=command, unit=UNIT)

    def set_target_force(self, force_val):
        """Writes the target force to be reached
        when gripping and holding a workpiece.
        It must be provided in 1/10th Newtons.
        The valid range is 0 to 400 for the RG2 and 0 to 1200 for the RG6.
        """
        self.client.write_register(address=0, value=force_val, unit=UNIT)

    def set_target_width(self, width_val):
        """Writes the target width between
        the finger to be moved to and maintained.
        It must be provided in 1/10th millimeters.
        The valid range is 0 to 1100 for the RG2 and 0 to 1600 for the RG6.
        Please note that the target width should be provided
        corrected for any fingertip offset,
        as it is measured between the insides of the aluminum fingers.
        """
        self.client.write_register(address=1, value=width_val, unit=UNIT)

    def close_gripper(self, force_val=400):
        """Closes gripper."""
        print("Start closing gripper.")
        self.client.write_registers(
            address=0, values=[force_val, 0, 16], unit=UNIT)

    def open_gripper(self, force_val=400):
        """Opens gripper."""
        print("Start opening gripper.")
        self.client.write_registers(
            address=0, values=[force_val, self.max_width, 16], unit=UNIT)

    def move_gripper(self, width_val, force_val=400):
        """Moves gripper to the specified width."""
        print("Start moving gripper.")
        self.client.write_registers(
            address=0, values=[force_val, width_val, 16], unit=UNIT)


# ---------------------------------------------------------------------------
# VG: VG10 / VGC10 vacuum grippers
# ---------------------------------------------------------------------------

# Register addresses
REG_CHANNEL_A = 0
REG_CHANNEL_B = 1
REG_CURRENT_LIMIT = 2
REG_VACUUM_A = 258
REG_VACUUM_B = 259

# Control mode values (upper byte)
MODE_RELEASE = 0x0000
MODE_GRIP = 0x0100
MODE_IDLE = 0x0200

# Target vacuum value (lower byte)
VACUUM_MAX = 0x00FF  # 100% vacuum


class VG(_ModbusDevice):

    def __init__(self, ip: str, port: int = 502):
        super().__init__(ip, port)

    def get_vacuum_limit(self) -> int:
        """Reads the current limit in mA (default 500 mA, max 1000 mA)."""
        return self._read_register(REG_CURRENT_LIMIT)

    def get_channelA_vacuum(self) -> int:
        """Reads the actual vacuum on Channel A (1/1000 of relative vacuum)."""
        return self._read_register(REG_VACUUM_A)

    def get_channelB_vacuum(self) -> int:
        """Reads the actual vacuum on Channel B (1/1000 of relative vacuum)."""
        return self._read_register(REG_VACUUM_B)

    # --- internal helpers ---

    def _set_channel_control(self, address: int, modename: str, command: int):
        """Sets the control mode and target vacuum for a channel.

        Args:
            address: Register address (REG_CHANNEL_A or REG_CHANNEL_B).
            modename: "Release", "Grip", or "Idle".
            command: Target vacuum in % (only used in Grip mode, max 80).
        """
        mode_map = {"Release": MODE_RELEASE, "Grip": MODE_GRIP, "Idle": MODE_IDLE}
        if modename not in mode_map:
            raise ValueError(
                f"Invalid modename '{modename}'. Choose from {list(mode_map)}")
        self.client.write_register(
            address=address, value=mode_map[modename] + command, unit=UNIT)

    def _vacuum_on_channel(self, address: int, read_fn, label: str, sleep_sec: float):
        """Writes grip command and polls vacuum every 0.1 s until sleep_sec elapses."""
        self.client.write_register(
            address=address, value=MODE_GRIP + VACUUM_MAX, unit=UNIT)
        log.info("Turn on the vacuum of %s.", label)
        start = time.time()
        while time.time() - start < sleep_sec:
            log.info("Current %s vacuum: %d", label, read_fn())
            time.sleep(0.1)

    def _release_vacuum_channel(self, address: int, label: str):
        """Writes release command and waits 1 second."""
        self.client.write_register(
            address=address, value=MODE_RELEASE, unit=UNIT)
        log.info("Release the vacuum of %s.", label)
        time.sleep(1.0)

    # --- public API ---

    def set_channelA_control(self, modename: str, command: int):
        """Controls channel A.

        modename: 'Release', 'Grip', or 'Idle'.
        command: Target vacuum in % (used only in Grip mode, max 80).
        """
        self._set_channel_control(REG_CHANNEL_A, modename, command)

    def set_channelB_control(self, modename: str, command: int):
        """Controls channel B.

        modename: 'Release', 'Grip', or 'Idle'.
        command: Target vacuum in % (used only in Grip mode, max 80).
        """
        self._set_channel_control(REG_CHANNEL_B, modename, command)

    def vacuum_on(self, sleep_sec: float = 1.0):
        """Turns on all vacuums (channel A and B simultaneously)."""
        commands = [MODE_GRIP + VACUUM_MAX, MODE_GRIP + VACUUM_MAX]
        self.client.write_registers(address=REG_CHANNEL_A, values=commands, unit=UNIT)
        log.info("Turn on all vacuums.")
        start = time.time()
        while time.time() - start < sleep_sec:
            log.info(
                "Current vacuums, channel A: %d, channel B: %d",
                self.get_channelA_vacuum(), self.get_channelB_vacuum())
            time.sleep(0.1)

    def release_vacuum(self):
        """Releases all vacuums (channel A and B simultaneously)."""
        commands = [MODE_RELEASE, MODE_RELEASE]
        self.client.write_registers(address=REG_CHANNEL_A, values=commands, unit=UNIT)
        log.info("Release all vacuums.")
        time.sleep(1.0)

    def vacuum_on_channelA(self, sleep_sec: float = 1.0):
        """Turns on the vacuum of channel A."""
        self._vacuum_on_channel(
            REG_CHANNEL_A, self.get_channelA_vacuum, "channel A", sleep_sec)

    def vacuum_on_channelB(self, sleep_sec: float = 1.0):
        """Turns on the vacuum of channel B."""
        self._vacuum_on_channel(
            REG_CHANNEL_B, self.get_channelB_vacuum, "channel B", sleep_sec)

    def release_vacuum_channelA(self):
        """Releases the vacuum of channel A."""
        self._release_vacuum_channel(REG_CHANNEL_A, "channel A")

    def release_vacuum_channelB(self):
        """Releases the vacuum of channel B."""
        self._release_vacuum_channel(REG_CHANNEL_B, "channel B")


# ---------------------------------------------------------------------------
# SD: Screwdriver
# ---------------------------------------------------------------------------

CONN_ERR = -2
RET_OK = 0
RET_FAIL = -1


class SD():
    '''
    This class is for handling the Screw driver
    '''

    def __init__(self, bit_extender, ip_address):
        # To turn on/off error handling for this instance (def: ON)
        self.err_h = [True, True, True]

        try:
            self.cb = xmlrpc.client.ServerProxy("http://" + ip_address + ":41414/")
        except TimeoutError:
            print("Connection to ComputeBox failed!")

        self.min_shank_pos = 0 + bit_extender
        self.max_shank_pos = 55 + bit_extender

    def isconn(self, t_index):
        '''
        Returns with True if Screw driver is connected, False otherwise

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @return: True if connected, False otherwise
        @rtype: bool
        '''
        isSDConn = self.cb.cb_is_device_connected(t_index, 0x80)
        if not isSDConn:
            print("No Screw driver connected")
            return False
        else:
            return True

    def setErrhON(self, t_index):
        '''
        Turns ON error handling for all screwdriver commands
        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        '''
        self.err_h[t_index] = True

    def setErrhOFF(self, t_index):
        '''
        Turns OFF error handling for all screwdriver commands
        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        '''
        self.err_h[t_index] = False

    def getErrh(self, t_index):
        '''
        Gets if error handling is turned ON or OFF for the given instance

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @return: True if error handling is turned on for this instance, False if turned off
        @rtype: bool
        '''
        return self.err_h[t_index]

    def _err_handler(self, t_index):
        '''
        Checks and interprets command result and error code

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @return: True if error, False otherwise
        @rtype: bool
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR

        err_code = self.cb.sd_get_error_code(t_index)
        cmd_result = self.cb.sd_get_command_results(t_index)

        init_err_mask = 0xF0
        retval = True

        # Check the error code
        if err_code != 0:
            if (err_code & 0x04) != 0:
                print("Screw driver safety circuit triggered")
            if (err_code & 0x08) != 0:
                print("Screw driver not calibrated")

            init_err = err_code & init_err_mask

            # Check init errors
            if init_err == 0x10:
                print("Screw driver init error: Shank stall current not reached")
            elif init_err == 0x20:
                print("Screw driver init error: No shank index mark found")
            elif init_err == 0x30:
                print("Screw driver init error: Unable to home shank")
            elif init_err == 0x40:
                print("Screw driver init error: Invalid shank index placement")
            elif init_err == 0x50:
                print("Screw driver init error: No torque index mark found")
            elif init_err == 0x60:
                print("Screw driver init error: Torque difference overflow")
            elif init_err == 0x70:
                print("Screw driver init error: Index mark value has changed (clean encoder disk)")

            if (err_code & 0x100):
                print("Wrong Quick changer type for the Screw driver")
            if (err_code & 0x200):
                print("Wrong Power Supply Type for the screw driver")
        else:
            # No error
            retval = False

        # Check command result
        cmd_res_msg = None
        if cmd_result != 0:
            retval = True
            # Interpret command result
            if cmd_result == 1:
                cmd_res_msg = "Unknown command"
            elif cmd_result == 2:
                cmd_res_msg = "Not screwing in"
            elif cmd_result == 3:
                cmd_res_msg = "Timeout waiting for torque"
            elif cmd_result == 4:
                cmd_res_msg = "Torque exceeded prematurely"
            elif cmd_result == 5:
                cmd_res_msg = "Unable to loosen screw"
            elif cmd_result == 6:
                cmd_res_msg = "Shank reached the end"
            elif cmd_result == 7:
                cmd_res_msg = "Shank obstructed during move"
            else:
                cmd_res_msg = "Unknown command result"

            print("Screwdriver command result: " + cmd_res_msg)
        else:
            retval = False

        return retval

    def isBusy(self, t_index):
        '''
        Gets if the screw driver is busy or not

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @rtype: bool
        @return: True if busy, False otherwise
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR

        shank_busy = self.cb.sd_get_shank_busy(t_index)
        dev_busy = self.cb.sd_get_screwdriver_busy(t_index)

        if ((not shank_busy) and (not dev_busy)):
            return False
        else:
            return True

    def get_torque_grad(self, t_index):
        '''
        Gets the torque gradient result

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @rtype: float
        @return: Torque gradient
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR

        return self.cb.sd_get_torque_gradient(t_index)

    def get_shank_pos(self, t_index):
        '''
        Gets the current shank position

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @rtype: float
        @return: Shank position in mm
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR

        return self.cb.sd_get_shank_position(t_index)

    def get_force(self, t_index):
        '''
        Gets the current force

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @rtype: float
        @return: Current force in N
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR

        return self.cb.sd_get_force(t_index)

    def get_ach_torq(self, t_index):
        '''
        Gets the achieved torque

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @rtype: float
        @return: Achieved torque in Nm
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR

        return self.cb.sd_get_achieved_torque(t_index)

    def get_curr_torq(self, t_index):
        '''
        Gets the current torque

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @rtype: float
        @return: Current torque in Nm
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR

        return self.cb.sd_get_current_torque(t_index)

    def tighten(self, t_index, force, screw_len, torq, f_wait):
        '''
        Starts a screw tighten command

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @param force:  Screw in force in N (18-30)
        @type force: int
        @param screw_len: Screwing length in mm (0-35)
        @type screw_len: float
        @param torq: Screw in torque in Nm (0-5)
        @type torq: float
        @param f_wait: Wait for command to finish or not?
        @type f_wait: bool
        '''

        if self.isconn(t_index) is False:
            return CONN_ERR

        # Sanity check
        if force < 18 or force > 30:
            print("Invalid force parameter for tighten command, valid range: 18-30")
            return RET_FAIL

        if screw_len < 0.0 or screw_len > 35.0:
            print("Invalid screw length for tighten command, valid range: 0-35")
            return RET_FAIL

        if torq < 0.0 or torq > 5.0:
            print("Invalid torque parameter for tighten command, valid range: 0-5")
            return RET_FAIL

        self.cb.sd_tighten(t_index, int(force), float(screw_len), float(torq))

        timeout = False
        if f_wait:
            busy_cnt = 0
            f_busy = self.isBusy(t_index)
            while (f_busy is True):
                time.sleep(0.1)
                f_busy = self.isBusy(t_index)
                busy_cnt += 1
                if busy_cnt > 300:
                    print("Screw driver tighten command timeout")
                    timeout = True
                    break
            else:
                timeout = False

        # Check for error
        if self.err_h[t_index]:
            err_state = self._err_handler(t_index)
            # There was no error and no timeout
            if (err_state == False) and (timeout == False):
                return RET_OK
            else:
                return RET_FAIL
        # There was no error handling only check timeout
        else:
            if timeout:
                return RET_FAIL
            else:
                return RET_OK

    def loosen(self, t_index, force, screw_len, f_wait):
        '''
        Starts a screw loosening command

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @param force:  Screw loosen force in N (18-30)
        @type force: int
        @param screw_len: Length of the screw in mm (0-35)
        @type screw_len: float
        @param f_wait: Wait for command to finish or not?
        @type f_wait: bool
        '''

        if self.isconn(t_index) is False:
            return CONN_ERR

        # Sanity check
        if force < 18 or force > 30:
            print("Invalid force parameter for loosen command, valid range: 18-30")
            return RET_FAIL

        if screw_len < 0.0 or screw_len > 35.0:
            print("Invalid screw length for loosen command, valid range: 0-35")
            return RET_FAIL

        self.cb.sd_loosen(t_index, int(force), float(screw_len))

        timeout = False
        if f_wait:
            busy_cnt = 0
            f_busy = self.isBusy(t_index)
            while (f_busy is True):
                time.sleep(0.1)
                f_busy = self.isBusy(t_index)
                busy_cnt += 1
                if busy_cnt > 100:
                    print("Screw driver loosen command timeout")
                    timeout = True
                    break
            else:
                timeout = False

        # Check for error
        if self.err_h[t_index]:
            err_state = self._err_handler(t_index)
            # There was no error and no timeout
            if (err_state == False) and (timeout == False):
                return RET_OK
            else:
                return RET_FAIL
        # There was no error handling only check timeout
        else:
            if timeout:
                return RET_FAIL
            else:
                return RET_OK

    def pickup_screw(self, t_index, zforce, screw_len, f_wait):
        '''
        Starts a screw pickup command

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @param zforce:  Screw pickup force in N (18-30)
        @type zforce: int
        @param screw_len: Length of the screw in mm (0-35)
        @type screw_len: float
        @param f_wait: Wait for command to finish or not?
        @type f_wait: bool
        '''

        if self.isconn(t_index) is False:
            return CONN_ERR

        # Sanity check
        if zforce < 18 or zforce > 30:
            print("Invalid zforce parameter for pickup screw command, valid range: 18-30")
            return RET_FAIL

        if screw_len < 0.0 or screw_len > 35.0:
            print("Invalid screw length for pickup screw command, valid range: 0-35")
            return RET_FAIL

        self.cb.sd_pickup_screw(t_index, int(zforce), float(screw_len))

        timeout = False
        if f_wait:
            busy_cnt = 0
            f_busy = self.isBusy(t_index)
            while (f_busy is True):
                time.sleep(0.1)
                f_busy = self.isBusy(t_index)
                busy_cnt += 1
                if busy_cnt > 100:
                    print("Screw driver pickup screw command timeout")
                    timeout = True
                    break
            else:
                timeout = False

        # Check for error
        if self.err_h[t_index]:
            err_state = self._err_handler(t_index)
            # There was no error and no timeout
            if (err_state == False) and (timeout == False):
                return RET_OK
            else:
                return RET_FAIL
        # There was no error handling only check timeout
        else:
            if timeout:
                return RET_FAIL
            else:
                return RET_OK

    def move_shank(self, t_index, shank_pos, f_wait):
        '''
        Moves the shank to the given position

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        @param shank_pos:  Shank position in mm (0-55)
        @type shank_pos: int
        @param f_wait: Wait for command to finish or not?
        @type f_wait: bool
        '''

        if self.isconn(t_index) is False:
            return CONN_ERR

        # Sanity check
        if shank_pos < self.min_shank_pos or shank_pos > self.max_shank_pos:
            print("Invalid shank position parameter for move shank command, valid range: " + str(self.min_shank_pos) + "-" + str(self.max_shank_pos))
            return RET_FAIL

        self.cb.sd_move_shank(t_index, int(shank_pos))

        timeout = False
        if f_wait:
            busy_cnt = 0
            f_busy = self.isBusy(t_index)
            while (f_busy is True):
                time.sleep(0.1)
                f_busy = self.isBusy(t_index)
                busy_cnt += 1
                if busy_cnt > 30:
                    print("Screw driver move shank command timeout!")
                    timeout = True
                    break
            else:
                timeout = False

        #  Check for error
        if self.err_h[t_index]:
            err_state = self._err_handler(t_index)
            # There was no error and no timeout
            if (err_state == False) and (timeout == False):
                return RET_OK
            else:
                return RET_FAIL
        # There was no error handling only check timeout
        else:
            if timeout:
                return RET_FAIL
            else:
                return RET_OK

    def halt(self, t_index):
        '''
        Stops the Screw driver

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        '''

        self.cb.sd_stop(t_index)

    def resetpower(self, t_index):
        '''
        Resets the power of the screwdriver\n
        Needs to be issued after safety event

        @param t_index: The position of the device (0 for single, 1 for dual primary, 2 for dual secondary)
        @type t_index: int
        '''
        if self.isconn(t_index) is False:
            return CONN_ERR
