"""Optional Linux launcher navigation through the same SDL3 library as the game."""
import ctypes as c
from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication, QAbstractButton, QComboBox, QAbstractSlider, QTabBar

# SDL_GamepadButton and SDL_INIT_GAMEPAD
SOUTH, EAST, START, LB, RB, UP, DOWN, LEFT, RIGHT = 0, 1, 6, 9, 10, 11, 12, 13, 14
GAMEPAD = 0x2000


class Controller:
    def __init__(self):
        self.lib = c.CDLL("libSDL3.so.0")
        ptr, num = c.c_void_p, c.c_int
        for name, result, args in (
            ("InitSubSystem", c.c_bool, [c.c_uint32]),
            ("QuitSubSystem", None, [c.c_uint32]),
            ("GetGamepads", c.POINTER(c.c_uint32), [c.POINTER(num)]),
            ("OpenGamepad", ptr, [c.c_uint32]), ("CloseGamepad", None, [ptr]),
            ("GamepadConnected", c.c_bool, [ptr]), ("UpdateGamepads", None, []),
            ("GetGamepadButton", c.c_bool, [ptr, num]),
            ("GetGamepadAxis", c.c_int16, [ptr, num]), ("free", None, [ptr]),
            ("PumpEvents", None, []), ("FlushEvents", None, [c.c_uint32, c.c_uint32]),
        ):
            fn = getattr(self.lib, "SDL_" + name)
            fn.argtypes, fn.restype = args, result
        if not self.lib.SDL_InitSubSystem(GAMEPAD):
            raise OSError("SDL3 gamepad subsystem unavailable")
        self.pad = None

    def close(self):
        if self.pad:
            self.lib.SDL_CloseGamepad(self.pad)
            self.pad = None
        self.lib.SDL_QuitSubSystem(GAMEPAD)

    def read(self):
        s = self.lib
        s.SDL_PumpEvents()
        s.SDL_FlushEvents(0x600, 0x6ff)
        if self.pad and not s.SDL_GamepadConnected(self.pad):
            s.SDL_CloseGamepad(self.pad)
            self.pad = None
        if not self.pad:
            size = c.c_int()
            ids = s.SDL_GetGamepads(c.byref(size))
            if ids:
                if size.value:
                    self.pad = s.SDL_OpenGamepad(ids[0])
                s.SDL_free(ids)
            return set()
        s.SDL_UpdateGamepads()
        pressed = {b for b in (SOUTH, EAST, START, LB, RB, UP, DOWN, LEFT, RIGHT)
                   if s.SDL_GetGamepadButton(self.pad, b)}
        for axis, negative, positive in ((0, LEFT, RIGHT), (1, UP, DOWN)):
            v = s.SDL_GetGamepadAxis(self.pad, axis)
            if abs(v) > 18000:
                pressed.add(negative if v < 0 else positive)
        return pressed


def navigate(window, button):
    app = QApplication.instance()
    popup = app.activePopupWidget()
    dialog = app.activeModalWidget()
    target = app.focusWidget() or dialog or window
    if not popup and not dialog:
        if button in (LB, RB):
            tabs = window.tabs
            tabs.setCurrentIndex((tabs.currentIndex() + (1 if button == RB else -1)) % tabs.count())
            tabs.tabBar().setFocus()
            return
        if button == START:
            window.launch_button.click()
            return
        if button == EAST:
            window.tabs.setCurrentWidget(window.game_tab)
            window.launch_button.setFocus()
            return
        if button in (UP, DOWN) or (button in (LEFT, RIGHT) and
                not isinstance(target, (QComboBox, QAbstractSlider, QTabBar))):
            window.focusNextPrevChild(button in (RIGHT, DOWN))
            return
    if button == SOUTH and isinstance(target, QAbstractButton):
        target.click()
        return
    if button == SOUTH and isinstance(target, QComboBox) and not popup:
        target.showPopup()
        return
    keys = {SOUTH: Qt.Key.Key_Return, EAST: Qt.Key.Key_Escape,
            UP: Qt.Key.Key_Up, DOWN: Qt.Key.Key_Down,
            LEFT: Qt.Key.Key_Left, RIGHT: Qt.Key.Key_Right}
    if button in keys:
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            app.postEvent(target, QKeyEvent(kind, keys[button], Qt.KeyboardModifier.NoModifier))


def install(window):
    try:
        device = Controller()
    except (OSError, AttributeError) as exc:
        window.log.write(f"Controller navigation unavailable: {exc}")
        return
    timer = QTimer(window)
    previous = set()

    def poll():
        nonlocal previous
        pressed = device.read()
        timer.setInterval(32 if device.pad else 800)
        new, previous = pressed - previous, pressed
        if not window.process and QApplication.applicationState() == Qt.ApplicationState.ApplicationActive and new:
            navigate(window, min(new))

    timer.timeout.connect(poll)
    QApplication.instance().aboutToQuit.connect(device.close)
    timer.start(200)
