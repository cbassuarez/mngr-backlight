"""Drive a Mac's keyboard backlight through CoreBrightness.

macOS has no public API for the keyboard backlight. The brightness keys and
Control Center use ``KeyboardBrightnessClient`` from the private
CoreBrightness framework, so this module calls it through the Objective-C
runtime with ctypes. Nothing here persists a setting: every write passes
``commit: NO``, and callers restore the level they found.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import sys
from typing import Any

_FRAMEWORK = "/System/Library/PrivateFrameworks/CoreBrightness.framework/CoreBrightness"


class BacklightUnavailable(RuntimeError):
    """Raised when this machine has no keyboard backlight we can drive."""


class _ObjC:
    """The few Objective-C runtime calls this module needs."""

    def __init__(self) -> None:
        if sys.platform != "darwin":
            raise BacklightUnavailable("keyboard backlight control needs macOS")
        library = ctypes.util.find_library("objc")
        if library is None:
            raise BacklightUnavailable("the Objective-C runtime was not found")
        self._lib = ctypes.cdll.LoadLibrary(library)
        try:
            ctypes.cdll.LoadLibrary(_FRAMEWORK)
        except OSError as error:
            raise BacklightUnavailable(f"CoreBrightness could not be loaded: {error}") from error
        self._lib.objc_getClass.restype = ctypes.c_void_p
        self._lib.objc_getClass.argtypes = [ctypes.c_char_p]
        self._lib.sel_registerName.restype = ctypes.c_void_p
        self._lib.sel_registerName.argtypes = [ctypes.c_char_p]
        self._msg_send = ctypes.cast(self._lib.objc_msgSend, ctypes.c_void_p).value
        self._prototypes: dict[tuple[Any, ...], Any] = {}

    def get_class(self, name: str) -> int:
        return self._lib.objc_getClass(name.encode()) or 0

    def send(self, restype: Any, receiver: int, selector: str, *args: tuple[Any, Any]) -> Any:
        """Call objc_msgSend with an exact prototype, which arm64 requires."""
        argtypes = tuple(kind for kind, _ in args)
        key = (restype, argtypes)
        function = self._prototypes.get(key)
        if function is None:
            prototype = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)
            function = prototype(self._msg_send)
            self._prototypes[key] = function
        return function(receiver, self._lib.sel_registerName(selector.encode()), *(value for _, value in args))


class KeyboardBacklight:
    """The built-in keyboard's backlight, read and written as a level from 0 to 1."""

    def __init__(self) -> None:
        self._objc = _ObjC()
        client_class = self._objc.get_class("KeyboardBrightnessClient")
        if not client_class:
            raise BacklightUnavailable("this macOS has no KeyboardBrightnessClient")
        send = self._objc.send
        self._client = send(ctypes.c_void_p, send(ctypes.c_void_p, client_class, "alloc"), "init")
        if not self._client:
            raise BacklightUnavailable("KeyboardBrightnessClient could not be created")
        self.keyboard_id = self._find_keyboard()

    def _find_keyboard(self) -> int:
        send = self._objc.send
        ids = send(ctypes.c_void_p, self._client, "copyKeyboardBacklightIDs")
        if not ids:
            raise BacklightUnavailable("no keyboard backlight was found")
        try:
            count = send(ctypes.c_uint64, ids, "count")
            found = []
            for index in range(count):
                number = send(ctypes.c_void_p, ids, "objectAtIndex:", (ctypes.c_uint64, index))
                found.append(send(ctypes.c_uint64, number, "unsignedLongLongValue"))
        finally:
            send(None, ids, "release")
        if not found:
            raise BacklightUnavailable("no keyboard backlight was found")
        built_in = [
            kid for kid in found if send(ctypes.c_bool, self._client, "isKeyboardBuiltIn:", (ctypes.c_uint64, kid))
        ]
        return (built_in or found)[0]

    def _ask(self, restype: Any, selector: str) -> Any:
        return self._objc.send(restype, self._client, selector, (ctypes.c_uint64, self.keyboard_id))

    @property
    def level(self) -> float:
        """The current backlight level, from 0 to 1."""
        return float(self._ask(ctypes.c_float, "brightnessForKeyboard:"))

    @property
    def is_auto_brightness_enabled(self) -> bool:
        return bool(self._ask(ctypes.c_bool, "isAutoBrightnessEnabledForKeyboard:"))

    @property
    def is_suppressed(self) -> bool:
        """True when macOS has turned the backlight off, for example with the display asleep."""
        return bool(self._ask(ctypes.c_bool, "isBacklightSuppressedOnKeyboard:"))

    def set_level(self, level: float, fade_ms: int = 0) -> bool:
        """Move the backlight to ``level`` over ``fade_ms`` without saving it as the user's setting."""
        level = min(1.0, max(0.0, level))
        return bool(
            self._objc.send(
                ctypes.c_bool,
                self._client,
                "setBrightness:fadeSpeed:commit:forKeyboard:",
                (ctypes.c_float, level),
                (ctypes.c_int, int(fade_ms)),
                (ctypes.c_bool, False),
                (ctypes.c_uint64, self.keyboard_id),
            )
        )

    def suspend_idle_dimming(self, is_suspended: bool) -> bool:
        """Keep the backlight from dimming while the keyboard sits idle, or let it dim again."""
        return bool(
            self._objc.send(
                ctypes.c_bool,
                self._client,
                "suspendIdleDimming:forKeyboard:",
                (ctypes.c_bool, is_suspended),
                (ctypes.c_uint64, self.keyboard_id),
            )
        )
