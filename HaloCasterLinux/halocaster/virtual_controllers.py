"""
Virtual Xbox 360 Controllers via Linux uinput.

Creates 4 virtual gamepad devices (Bot Pad 1-4) that SDL2/xemu will
recognise as Xbox 360 controllers.  Each pad exposes:
  - A button
  - Left stick  (up / down / left / right)
  - Right trigger

Keyboard mapping reference (for manual control via xdotool):

  Bot Pad 1:  z=A   r=Up  f=Down  c=Left  v=Right  e=RT
  Bot Pad 2:  t=A   y=Up  h=Down  g=Left  j=Right  u=RT
  Bot Pad 3:  i=A   o=Up  l=Down  k=Left  ;=Right  p=RT
  Bot Pad 4:  1=A   2=Up  3=Down  4=Left  5=Right  6=RT
"""

import os
import time
import threading
from typing import Optional, List

try:
    import evdev
    from evdev import UInput, AbsInfo, ecodes
    EVDEV_AVAILABLE = True
except ImportError:
    EVDEV_AVAILABLE = False

try:
    from pynput import keyboard as pynput_keyboard
    PYNPUT_AVAILABLE = True
except ImportError:
    PYNPUT_AVAILABLE = False

# Xbox 360 controller USB IDs
XBOX360_VENDOR = 0x045E
XBOX360_PRODUCT = 0x028E
XBOX360_VERSION = 0x0110

# Axis ranges matching a real Xbox 360 controller
STICK_MIN = -32768
STICK_MAX = 32767
TRIGGER_MIN = 0
TRIGGER_MAX = 255

# Keyboard-to-controller mapping (xdotool key names)
# Each entry: (xdotool_key, pad_index 0-3, action)
# Actions: 'a', 'up', 'down', 'left', 'right', 'rt'
KEYBOARD_MAP = {
    # Bot Pad 1
    'z': (0, 'a'),
    'r': (0, 'up'),
    'f': (0, 'down'),
    'c': (0, 'left'),
    'v': (0, 'right'),
    'e': (0, 'rt'),
    # Bot Pad 2
    't': (1, 'a'),
    'y': (1, 'up'),
    'h': (1, 'down'),
    'g': (1, 'left'),
    'j': (1, 'right'),
    'u': (1, 'rt'),
    # Bot Pad 3
    'i': (2, 'a'),
    'o': (2, 'up'),
    'l': (2, 'down'),
    'k': (2, 'left'),
    'semicolon': (2, 'right'),
    'p': (2, 'rt'),
    # Bot Pad 4
    '1': (3, 'a'),
    '2': (3, 'up'),
    '3': (3, 'down'),
    '4': (3, 'left'),
    '5': (3, 'right'),
    '6': (3, 'rt'),
}


class VirtualController:
    """A single virtual Xbox 360 controller backed by uinput."""

    def __init__(self, name: str, index: int):
        self.name = name
        self.index = index
        self._device: Optional[UInput] = None

    def create(self) -> bool:
        """Create the uinput device. Returns True on success."""
        if not EVDEV_AVAILABLE:
            print(f"[VPad] evdev not installed – cannot create {self.name}")
            return False

        capabilities = {
            ecodes.EV_KEY: [
                ecodes.BTN_A,
                ecodes.BTN_B,
                ecodes.BTN_X,
                ecodes.BTN_Y,
                ecodes.BTN_TL,     # LB
                ecodes.BTN_TR,     # RB
                ecodes.BTN_SELECT, # Back
                ecodes.BTN_START,
                ecodes.BTN_THUMBL, # Left stick click
                ecodes.BTN_THUMBR, # Right stick click
                ecodes.BTN_MODE,   # Guide
            ],
            ecodes.EV_ABS: [
                # Left stick X
                (ecodes.ABS_X, AbsInfo(
                    value=0, min=STICK_MIN, max=STICK_MAX,
                    fuzz=16, flat=128, resolution=0)),
                # Left stick Y
                (ecodes.ABS_Y, AbsInfo(
                    value=0, min=STICK_MIN, max=STICK_MAX,
                    fuzz=16, flat=128, resolution=0)),
                # Right stick X
                (ecodes.ABS_RX, AbsInfo(
                    value=0, min=STICK_MIN, max=STICK_MAX,
                    fuzz=16, flat=128, resolution=0)),
                # Right stick Y
                (ecodes.ABS_RY, AbsInfo(
                    value=0, min=STICK_MIN, max=STICK_MAX,
                    fuzz=16, flat=128, resolution=0)),
                # Left trigger
                (ecodes.ABS_Z, AbsInfo(
                    value=0, min=TRIGGER_MIN, max=TRIGGER_MAX,
                    fuzz=0, flat=0, resolution=0)),
                # Right trigger
                (ecodes.ABS_RZ, AbsInfo(
                    value=0, min=TRIGGER_MIN, max=TRIGGER_MAX,
                    fuzz=0, flat=0, resolution=0)),
                # D-pad (hat)
                (ecodes.ABS_HAT0X, AbsInfo(
                    value=0, min=-1, max=1,
                    fuzz=0, flat=0, resolution=0)),
                (ecodes.ABS_HAT0Y, AbsInfo(
                    value=0, min=-1, max=1,
                    fuzz=0, flat=0, resolution=0)),
            ],
        }

        try:
            self._device = UInput(
                capabilities,
                name=self.name,
                vendor=XBOX360_VENDOR,
                product=XBOX360_PRODUCT,
                version=XBOX360_VERSION,
            )
            # .device may be None in some container environments
            dev_path = '(unknown)'
            try:
                if self._device.device:
                    dev_path = self._device.device.path
            except Exception:
                pass
            print(f"[VPad] Created {self.name} → {dev_path}")
            return True
        except Exception as e:
            print(f"[VPad] Failed to create {self.name}: {e}")
            return False

    def destroy(self):
        """Remove the uinput device."""
        if self._device:
            try:
                self._device.close()
            except Exception:
                pass
            self._device = None

    @property
    def alive(self) -> bool:
        return self._device is not None

    # ── Input helpers ──────────────────────────────────────────

    def _syn(self):
        if self._device:
            self._device.syn()

    def press_a(self):
        """Press and immediately release the A button."""
        if not self._device:
            return
        self._device.write(ecodes.EV_KEY, ecodes.BTN_A, 1)
        self._syn()
        time.sleep(0.08)
        self._device.write(ecodes.EV_KEY, ecodes.BTN_A, 0)
        self._syn()

    def hold_a(self, pressed: bool):
        """Hold (True) or release (False) the A button."""
        if not self._device:
            return
        self._device.write(ecodes.EV_KEY, ecodes.BTN_A, 1 if pressed else 0)
        self._syn()

    def set_left_stick(self, x: int = 0, y: int = 0):
        """Set left stick position.  x/y in [-32768, 32767].
        Negative Y = up (standard gamepad convention)."""
        if not self._device:
            return
        self._device.write(ecodes.EV_ABS, ecodes.ABS_X, max(STICK_MIN, min(STICK_MAX, x)))
        self._device.write(ecodes.EV_ABS, ecodes.ABS_Y, max(STICK_MIN, min(STICK_MAX, y)))
        self._syn()

    def set_right_trigger(self, value: int = 0):
        """Set right trigger.  0 = released, 255 = fully pressed."""
        if not self._device:
            return
        self._device.write(ecodes.EV_ABS, ecodes.ABS_RZ, max(TRIGGER_MIN, min(TRIGGER_MAX, value)))
        self._syn()

    # Convenience direction helpers
    def stick_left(self):
        self.set_left_stick(x=STICK_MIN, y=0)

    def stick_right(self):
        self.set_left_stick(x=STICK_MAX, y=0)

    def stick_up(self):
        self.set_left_stick(x=0, y=STICK_MIN)

    def stick_down(self):
        self.set_left_stick(x=0, y=STICK_MAX)

    def stick_center(self):
        self.set_left_stick(x=0, y=0)

    def trigger_pull(self):
        self.set_right_trigger(TRIGGER_MAX)

    def trigger_release(self):
        self.set_right_trigger(0)


class VirtualControllerManager:
    """Manages the four Bot Pad virtual controllers."""

    NUM_PADS = 4

    def __init__(self):
        self.pads: List[VirtualController] = [
            VirtualController(f"Bot Pad {i+1}", i)
            for i in range(self.NUM_PADS)
        ]
        self._created = False

    def create_all(self) -> dict:
        """Create all 4 virtual controllers.
        Returns dict with creation results for debug logging."""
        if not EVDEV_AVAILABLE:
            return {'success': False, 'error': 'python-evdev not installed'}

        # Make sure /dev/uinput exists
        if not os.path.exists('/dev/uinput'):
            return {'success': False,
                    'error': '/dev/uinput not found – load the uinput kernel module'}

        results = {}
        ok_count = 0
        for pad in self.pads:
            success = pad.create()
            results[pad.name] = success
            if success:
                ok_count += 1

        self._created = ok_count > 0
        results['success'] = ok_count == self.NUM_PADS
        results['created'] = ok_count
        return results

    def destroy_all(self):
        """Destroy all virtual controllers."""
        for pad in self.pads:
            pad.destroy()
        self._created = False

    @property
    def available(self) -> bool:
        return self._created and any(p.alive for p in self.pads)

    def pad(self, index: int) -> Optional[VirtualController]:
        if 0 <= index < len(self.pads):
            return self.pads[index]
        return None

    # ── Bulk actions on all pads ──────────────────────────────

    def all_stick_left(self):
        for p in self.pads:
            p.stick_left()

    def all_stick_right(self):
        for p in self.pads:
            p.stick_right()

    def all_stick_center(self):
        for p in self.pads:
            p.stick_center()

    def all_trigger_pull(self):
        for p in self.pads:
            p.trigger_pull()

    def all_trigger_release(self):
        for p in self.pads:
            p.trigger_release()

    def all_press_a(self):
        for p in self.pads:
            p.press_a()


class BotStrafe:
    """Bot Strafe automation – all 4 pads strafe L/R and shoot periodically.

    Pattern (repeating):
      - Strafe left  for 1 s  (left stick full-left on all pads)
      - Strafe right for 1 s  (left stick full-right on all pads)
      - Every 1 s fire right trigger (brief pull+release)
    """

    def __init__(self, manager: VirtualControllerManager):
        self.manager = manager
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._debug_callback = None  # function(message, type) for logging

    def set_debug_callback(self, cb):
        self._debug_callback = cb

    def _debug(self, msg: str, msg_type: str = 'info'):
        if self._debug_callback:
            self._debug_callback(msg, msg_type)

    def start(self):
        if self._running:
            return
        if not self.manager.available:
            self._debug('Bot Strafe: virtual controllers not available', 'error')
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._debug('Bot Strafe started (all 4 pads)', 'success')

    def stop(self):
        self._running = False
        if self._thread:
            self._thread = None
        # Center sticks and release triggers
        if self.manager.available:
            self.manager.all_stick_center()
            self.manager.all_trigger_release()
        self._debug('Bot Strafe stopped', 'info')

    def _loop(self):
        """Main strafe + shoot loop.

        Timeline per 2-second cycle:
          0.0 s  – strafe left begins + fire
          1.0 s  – strafe right begins + fire
          2.0 s  – repeat
        """
        STRAFE_DURATION = 1.0   # seconds per direction
        TICK = 0.05             # 50 ms poll interval for responsive stop

        while self._running:
            # ── Strafe LEFT + shoot ──
            self.manager.all_stick_left()
            self._fire_all()
            self._debug('Strafe LEFT + fire', 'info')
            elapsed = 0.0
            while elapsed < STRAFE_DURATION and self._running:
                time.sleep(TICK)
                elapsed += TICK

            if not self._running:
                break

            # ── Strafe RIGHT + shoot ──
            self.manager.all_stick_right()
            self._fire_all()
            self._debug('Strafe RIGHT + fire', 'info')
            elapsed = 0.0
            while elapsed < STRAFE_DURATION and self._running:
                time.sleep(TICK)
                elapsed += TICK

        # Clean up
        self.manager.all_stick_center()
        self.manager.all_trigger_release()

    def _fire_all(self):
        """Brief right-trigger pull on all pads."""
        self.manager.all_trigger_pull()
        time.sleep(0.1)
        self.manager.all_trigger_release()


class KeyboardBridge:
    """Monitors X11 keyboard events and maps them to Bot Pad inputs.

    Works system-wide via pynput — captures keys regardless of which
    window is focused (xemu VNC, HaloCaster web, etc.).

    Includes a watchdog that auto-restarts the listener if pynput's
    thread dies (e.g. when xemu's GTK menu grabs/releases focus).
    """

    # Map pynput char → KEYBOARD_MAP key
    _CHAR_REMAP = {';': 'semicolon'}

    _WATCHDOG_INTERVAL = 2.0  # seconds between liveness checks

    def __init__(self, manager: VirtualControllerManager):
        self.manager = manager
        self._listener = None
        self._watchdog_thread = None
        self._stopped = False

    def start(self):
        if not PYNPUT_AVAILABLE:
            print('[KeyboardBridge] pynput not installed – keyboard controls disabled')
            return
        if self._listener is not None:
            return
        self._stopped = False
        self._start_listener()
        # Start watchdog to auto-restart if listener dies
        if self._watchdog_thread is None:
            self._watchdog_thread = threading.Thread(
                target=self._watchdog_loop, daemon=True)
            self._watchdog_thread.start()

    def _start_listener(self):
        """Create and start a fresh pynput listener."""
        self._listener = pynput_keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self._listener.daemon = True
        self._listener.start()
        print('[KeyboardBridge] X11 keyboard listener started')

    def _watchdog_loop(self):
        """Periodically check if the listener is still alive and restart it."""
        while not self._stopped:
            time.sleep(self._WATCHDOG_INTERVAL)
            if self._stopped:
                break
            if self._listener is None or not self._listener.is_alive():
                print('[KeyboardBridge] Listener died — restarting…')
                # Clean up dead listener
                try:
                    if self._listener is not None:
                        self._listener.stop()
                except Exception:
                    pass
                self._listener = None
                try:
                    self._start_listener()
                except Exception as e:
                    print(f'[KeyboardBridge] Restart failed: {e}')

    def stop(self):
        self._stopped = True
        if self._listener:
            self._listener.stop()
            self._listener = None
        self._watchdog_thread = None

    def _key_name(self, key) -> Optional[str]:
        try:
            char = key.char
        except AttributeError:
            return None
        if char is None:
            return None
        return self._CHAR_REMAP.get(char, char.lower())

    def _on_press(self, key):
        try:
            name = self._key_name(key)
            if name is None:
                return
            mapping = KEYBOARD_MAP.get(name)
            if not mapping or not self.manager.available:
                return
            pad_index, action = mapping
            pad = self.manager.pad(pad_index)
            if not pad:
                return
            if action == 'a':
                pad.hold_a(True)
            elif action == 'up':
                pad.set_left_stick(y=STICK_MIN)
            elif action == 'down':
                pad.set_left_stick(y=STICK_MAX)
            elif action == 'left':
                pad.set_left_stick(x=STICK_MIN)
            elif action == 'right':
                pad.set_left_stick(x=STICK_MAX)
            elif action == 'rt':
                pad.trigger_pull()
        except Exception as e:
            print(f'[KeyboardBridge] on_press error: {e}')

    def _on_release(self, key):
        try:
            name = self._key_name(key)
            if name is None:
                return
            mapping = KEYBOARD_MAP.get(name)
            if not mapping or not self.manager.available:
                return
            pad_index, action = mapping
            pad = self.manager.pad(pad_index)
            if not pad:
                return
            if action == 'a':
                pad.hold_a(False)
            elif action in ('up', 'down', 'left', 'right'):
                pad.set_left_stick(x=0, y=0)
            elif action == 'rt':
                pad.trigger_release()
        except Exception as e:
            print(f'[KeyboardBridge] on_release error: {e}')
