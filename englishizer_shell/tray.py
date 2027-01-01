"""The Windows notification-area icon, built on ctypes + Shell_NotifyIconW.

No third-party tray dependency: a hidden window receives the icon's mouse and
menu messages on its own thread and forwards the chosen action to the app.
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

IS_WINDOWS = hasattr(ctypes, "windll") and hasattr(ctypes.windll, "user32")

WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_COMMAND = 0x0111
WM_DESTROY = 0x0002
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203
WM_LBUTTONUP = 0x0202

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x0001, 0x0002, 0x0004

MF_STRING, MF_SEPARATOR, MF_CHECKED = 0x0000, 0x0800, 0x0008
TPM_RIGHTBUTTON, TPM_RETURNCMD = 0x0002, 0x0100

ID_TOGGLE, ID_PAUSE, ID_QUIT = 1, 2, 3

_CALLBACK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                               wintypes.WPARAM, wintypes.LPARAM)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", _CALLBACK),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


class _NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", _GUID),
        ("hBalloonIcon", wintypes.HICON),
    ]


class _ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


if IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    _gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.DefWindowProcW.restype = ctypes.c_ssize_t
    _user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    _user32.RegisterClassW.restype = wintypes.ATOM
    _user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.PostQuitMessage.argtypes = [ctypes.c_int]
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    _user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.CreatePopupMenu.restype = wintypes.HMENU
    _user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    _user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, wintypes.HWND, wintypes.LPVOID]
    _user32.TrackPopupMenu.restype = ctypes.c_int
    _user32.DestroyMenu.argtypes = [wintypes.HMENU]
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.CreateIconIndirect.argtypes = [ctypes.POINTER(_ICONINFO)]
    _user32.CreateIconIndirect.restype = wintypes.HICON
    _user32.DestroyIcon.argtypes = [wintypes.HICON]
    _shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)]
    _shell32.Shell_NotifyIconW.restype = wintypes.BOOL
    _gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT,
                                    ctypes.c_void_p]
    _gdi32.CreateBitmap.restype = wintypes.HBITMAP
    _gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE


_GLYPH = (
    "................",
    "................",
    "................",
    "....########....",
    "....####........",
    "....###.........",
    "....##..........",
    "....########....",
    "....##..........",
    "....###.........",
    "....####........",
    "....########....",
    "................",
    "................",
    "................",
    "................",
)


def _make_icon():
    """A 16x16 icon: a blue 'E' on a transparent background."""
    gdi32 = _gdi32
    user32 = _user32
    colour = bytearray()
    for row in reversed(_GLYPH):                     # bitmaps are bottom-up
        for ch in row:
            colour += bytes((0xFF, 0x8C, 0x4F, 255)) if ch == "#" else b"\x00\x00\x00\x00"
    xor = gdi32.CreateBitmap(16, 16, 1, 32, ctypes.c_char_p(bytes(colour)))
    mask = gdi32.CreateBitmap(16, 16, 1, 1, ctypes.c_char_p(bytes(16 * 2)))
    info = _ICONINFO(fIcon=True, xHotspot=0, yHotspot=0, hbmMask=mask, hbmColor=xor)
    icon = user32.CreateIconIndirect(ctypes.byref(info))
    gdi32.DeleteObject(xor)
    gdi32.DeleteObject(mask)
    return icon


class TrayIcon:
    """Tray icon with a context menu: Show / Pause / Quit."""

    def __init__(self, on_toggle, on_pause, on_quit, is_paused=lambda: False,
                 tooltip="Englishizer — press Ctrl+Alt+E in any text field"):
        self.on_toggle = on_toggle
        self.on_pause = on_pause
        self.on_quit = on_quit
        self.is_paused = is_paused
        self.tooltip = tooltip
        self._hwnd = None
        self._thread = None
        self._ready = threading.Event()
        self._stop = False
        self._icon = None
        self._nid = None
        self._wndproc = None

    # ------------------------------------------------------------- lifecycle

    def start(self) -> None:
        if not IS_WINDOWS:
            return
        self._thread = threading.Thread(target=self._run, name="englishizer-tray", daemon=True)
        self._thread.start()
        self._ready.wait(2.0)

    def stop(self) -> None:
        self._stop = True
        if self._hwnd:
            try:
                _user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)
            except Exception:
                pass

    # --------------------------------------------------------------- window

    def _run(self) -> None:
        user32 = _user32
        shell32 = _shell32
        kernel32 = _kernel32

        self._wndproc = _CALLBACK(self._window_proc)
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = f"EnglishizerTray_{id(self):x}"
        wc = _WNDCLASSW()
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinstance
        wc.lpszClassName = class_name
        user32.RegisterClassW(ctypes.byref(wc))
        self._hwnd = user32.CreateWindowExW(0, class_name, "Englishizer", 0, 0, 0, 0, 0,
                                            None, None, hinstance, None)
        if not self._hwnd:
            return

        self._icon = _make_icon()
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._icon
        nid.szTip = self.tooltip[:127]
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        self._nid = nid
        self._ready.set()

        msg = wintypes.MSG()
        while not self._stop and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    def _window_proc(self, hwnd, msg, wparam, lparam):
        user32 = _user32
        if msg == WM_TRAY:
            if lparam == WM_RBUTTONUP:
                self._show_menu(hwnd)
                return 0
            if lparam in (WM_LBUTTONDBLCLK, WM_LBUTTONUP):
                self._safe(self.on_toggle)
                return 0
        elif msg == WM_COMMAND:
            command = wparam & 0xFFFF
            if command == ID_TOGGLE:
                self._safe(self.on_toggle)
            elif command == ID_PAUSE:
                self._safe(self.on_pause)
            elif command == ID_QUIT:
                self._safe(self.on_quit)
            return 0
        elif msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self, hwnd) -> None:
        user32 = _user32
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, ID_TOGGLE, "Show suggestions")
        flags = MF_STRING | (MF_CHECKED if self.is_paused() else 0)
        user32.AppendMenuW(menu, flags, ID_PAUSE, "Paused")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "Quit Englishizer")
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(hwnd)
        command = user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD, point.x, point.y, 0, hwnd, None)
        user32.PostMessageW(hwnd, 0, 0, 0)
        user32.DestroyMenu(menu)
        if command:
            self._safe({ID_TOGGLE: self.on_toggle, ID_PAUSE: self.on_pause, ID_QUIT: self.on_quit}.get(command))

    @staticmethod
    def _safe(callback) -> None:
        if callback is None:
            return
        try:
            callback()
        except Exception:
            pass
