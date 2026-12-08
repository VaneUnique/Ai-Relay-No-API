"""OS-level keyboard input for Windows.

Playwright's keystrokes travel over CDP. They are `isTrusted`, but they arrive
with `event.sourceCapabilities === null`, no scan codes and no real key repeat —
a fingerprint page scripts can test. `SendInput` injects at the OS level, so the
page sees ordinary hardware events, exactly like a person at the keyboard.
"""

from __future__ import annotations

import ctypes
import random
import threading
import time
from ctypes import wintypes

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_A = 0x41
VK_HOME = 0x24
VK_UP = 0x26
VK_DOWN = 0x28
VK_ESCAPE = 0x1B

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
_kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
_user32.GetWindowThreadProcessId.argtypes = (
    wintypes.HWND,
    ctypes.POINTER(wintypes.DWORD),
)
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD

SW_RESTORE = 9
SW_MINIMIZE = 6
_EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    # The union must be as large as MOUSEINPUT (the biggest member), otherwise
    # SendInput rejects the struct with ERROR_INVALID_PARAMETER.
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_user32.SendInput.argtypes = (
    wintypes.UINT,
    ctypes.POINTER(_INPUT),
    ctypes.c_int,
)
_user32.SendInput.restype = wintypes.UINT


def _send(*events: _INPUT) -> None:
    count = len(events)
    array = (_INPUT * count)(*events)
    sent = _user32.SendInput(count, array, ctypes.sizeof(_INPUT))
    if sent != count:
        raise OSError(ctypes.get_last_error(), "SendInput failed")


def _key(vk: int, keyup: bool = False) -> _INPUT:
    return _INPUT(
        type=INPUT_KEYBOARD,
        u=_INPUTUNION(
            ki=_KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if keyup else 0, 0, 0)
        ),
    )


def _unicode(ch: str) -> list[_INPUT]:
    """Key events for one character, using UTF-16 code units."""
    raw = ch.encode("utf-16-le")
    events: list[_INPUT] = []
    for i in range(0, len(raw), 2):
        code = int.from_bytes(raw[i : i + 2], "little")
        events.append(
            _INPUT(
                type=INPUT_KEYBOARD,
                u=_INPUTUNION(
                    ki=_KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0)
                ),
            )
        )
        events.append(
            _INPUT(
                type=INPUT_KEYBOARD,
                u=_INPUTUNION(
                    ki=_KEYBDINPUT(
                        0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0
                    )
                ),
            )
        )
    return events


def foreground_title() -> str:
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def window_exe(hwnd) -> str:
    """Executable behind a window. Electron apps (e.g. OpenCode) share Chrome's
    window class, so the class alone is not enough to trust a window."""
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if not _kernel32.QueryFullProcessImageNameW(
            handle, 0, buf, ctypes.byref(size)
        ):
            return ""
        return buf.value
    finally:
        _kernel32.CloseHandle(handle)


def _is_chrome(hwnd) -> bool:
    exe = window_exe(hwnd)
    return exe.lower().endswith("\\chrome.exe")


_NT_QUERY = 60  # ProcessCommandLineInformation
_ntdll = ctypes.WinDLL("ntdll")
_ntdll.NtQueryInformationProcess.argtypes = (
    wintypes.HANDLE,
    wintypes.ULONG,
    ctypes.c_void_p,
    wintypes.ULONG,
    ctypes.POINTER(wintypes.ULONG),
)
_ntdll.NtQueryInformationProcess.restype = ctypes.c_long


class _UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


def _command_line(pid: int) -> str:
    """Command line of a process, so a window can be matched to a profile.

    Window titles are ambiguous: the user's normal Chrome can show the same
    Gemini tab. The command line carries `--user-data-dir`, which is unique to
    the browser instance this app launched.
    """
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.ULONG(0)
        _ntdll.NtQueryInformationProcess(
            handle, _NT_QUERY, None, 0, ctypes.byref(size)
        )
        if not size.value:
            return ""
        buffer = ctypes.create_string_buffer(size.value)
        status = _ntdll.NtQueryInformationProcess(
            handle, _NT_QUERY, buffer, size.value, ctypes.byref(size)
        )
        if status != 0:
            return ""
        raw = _UNICODE_STRING.from_buffer(buffer)
        if not raw.Buffer or not raw.Length:
            return ""
        return ctypes.wstring_at(raw.Buffer, raw.Length // 2)
    except Exception:  # noqa: BLE001 - diagnostics must not crash automation
        return ""
    finally:
        _kernel32.CloseHandle(handle)


_CMD_CACHE: dict[int, tuple[float, str]] = {}
_CMD_TTL = 5.0  # seconds; PIDs are reused, so never trust a stale entry


def window_pid(hwnd) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def process_matches_profile(pid: int, hint: str) -> bool:
    if not hint:
        return True
    cursor = pid
    now = time.monotonic()
    for _ in range(6):
        if not cursor:
            break
        cached = _CMD_CACHE.get(cursor)
        if cached is None or now - cached[0] > _CMD_TTL:
            cached = (now, _command_line(cursor).lower())
            _CMD_CACHE[cursor] = cached
        if hint.lower() in cached[1]:
            return True
        cursor = _parent_pid(cursor)
    return False


class _PROCESS_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Reserved1", ctypes.c_void_p),
        ("PebBaseAddress", ctypes.c_void_p),
        ("Reserved2", ctypes.c_void_p * 2),
        ("UniqueProcessId", ctypes.c_void_p),
        ("InheritedFromUniqueProcessId", ctypes.c_void_p),
    ]


def _parent_pid(pid: int) -> int:
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return 0
    try:
        info = _PROCESS_BASIC_INFORMATION()
        size = wintypes.ULONG(0)
        status = _ntdll.NtQueryInformationProcess(
            handle, 0, ctypes.byref(info), ctypes.sizeof(info), ctypes.byref(size)
        )
        if status != 0:
            return 0
        return int(info.InheritedFromUniqueProcessId or 0)
    except Exception:  # noqa: BLE001
        return 0
    finally:
        _kernel32.CloseHandle(handle)


def _site_words(site: str | None) -> tuple[str, ...]:
    """Window-title words that identify one of the sites we drive."""
    if site:
        return (site.lower(),)
    return ("gemini", "chatgpt", "google")


def foreground_is_browser(profile_hint: str | None = None, site: str | None = None) -> bool:
    """Guard: never type into whatever window happens to be in front.

    Only inject while a real Chrome window with the expected site focused is in
    the foreground; otherwise raise so the caller can re-focus it. When
    `profile_hint` is given, the window must belong to that Chrome profile.
    When `site` is given ("gemini" or "chatgpt"), the foreground *tab* must be
    that site too, not just another site in the same browser window.
    """
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return False
    buf = ctypes.create_unicode_buffer(64)
    _user32.GetClassNameW(hwnd, buf, 64)
    if buf.value != "Chrome_WidgetWin_1" or not _is_chrome(hwnd):
        return False
    if profile_hint and not process_matches_profile(window_pid(hwnd), profile_hint):
        return False
    title = foreground_title().lower()
    return any(word in title for word in _site_words(site))


class NotFocused(RuntimeError):
    pass


# Typing runs on a worker thread, which asyncio cannot interrupt. Quitting the
# app must still stop real keystrokes before Chrome is closed, so the thread
# checks this flag between characters.
_typing_cancelled = threading.Event()


def cancel_typing() -> None:
    _typing_cancelled.set()


def begin_typing() -> None:
    _typing_cancelled.clear()


def _chrome_windows() -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []

    def visit(hwnd, _lparam):
        cls = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(hwnd, cls, 64)
        if cls.value != "Chrome_WidgetWin_1" or not _user32.IsWindowVisible(hwnd):
            return True
        if not _is_chrome(hwnd):
            return True
        title = ctypes.create_unicode_buffer(256)
        _user32.GetWindowTextW(hwnd, title, 256)
        if title.value.strip():
            found.append((hwnd, title.value))
        return True

    _user32.EnumWindows(_EnumWindowsProc(visit), 0)
    return found


def focus_browser_window(
    profile_hint: str | None = None, site: str | None = None
) -> str:
    """Raise the Chrome-family window showing one of our sites.

    Playwright's `bring_to_front` activates the tab but Windows can ignore the
    window activation when another app owns the foreground. Attaching to the
    foreground thread unlocks SetForegroundWindow.

    `profile_hint` pins this to the Chrome instance launched with our own
    `--user-data-dir`, never the user's everyday browser. `site` pins it to the
    expected tab, so a Gemini stage can never raise the ChatGPT tab.

    Returns only after the *verified* foreground window is the one we raised;
    Windows can silently refuse SetForegroundWindow, and pretending otherwise
    would let the caller believe keystrokes are headed to Chrome.
    """
    candidates = 0
    for hwnd, title in _chrome_windows():
        lowered = title.lower()
        if not any(word in lowered for word in _site_words(site)):
            continue
        if profile_hint and not process_matches_profile(window_pid(hwnd), profile_hint):
            continue
        candidates += 1
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, SW_RESTORE)
        foreground = _user32.GetForegroundWindow()
        current_tid = _kernel32.GetCurrentThreadId()
        attached: list[int] = []
        for owner in (foreground, hwnd):
            tid = _user32.GetWindowThreadProcessId(owner, None) if owner else 0
            if tid and tid != current_tid and tid not in attached:
                if _user32.AttachThreadInput(current_tid, tid, True):
                    attached.append(tid)
        try:
            _user32.BringWindowToTop(hwnd)
            _user32.SetForegroundWindow(hwnd)
            _user32.SetFocus(hwnd)
        finally:
            for tid in attached:
                _user32.AttachThreadInput(current_tid, tid, False)
        time.sleep(0.4)
        if foreground_is_browser(profile_hint, site):
            return foreground_title()
    raise NotFocused(
        ("could not raise the Chrome window" if candidates else "no Chrome window")
        + (f" for profile {profile_hint!r}" if profile_hint else "")
        + (f" showing {site}" if site else " showing Gemini or ChatGPT")
        + f" (foreground is {foreground_title()!r})"
    )


def minimize_profile_windows(profile_hint: str | None = None) -> int:
    """Minimize every Chrome window belonging to our profile (background mode).

    A minimized window still presents a visible page to web content (Chrome
    does not report it hidden), so CDP driving keeps working — including
    Gemini's Neon mode, which refuses fully headless sessions — while the
    user never sees the window and it never takes focus.
    """
    count = 0
    for hwnd, _title in _chrome_windows():
        if profile_hint and not process_matches_profile(
            window_pid(hwnd), profile_hint
        ):
            continue
        _user32.ShowWindow(hwnd, SW_MINIMIZE)
        count += 1
    return count


def press_enter(profile_hint: str | None = None, site: str | None = None) -> None:
    if _typing_cancelled.is_set():
        raise NotFocused("typing was cancelled")
    if not foreground_is_browser(profile_hint, site):
        raise NotFocused(
            f"refusing to press Enter: foreground is {foreground_title()!r}"
        )
    _send(_key(VK_RETURN), _key(VK_RETURN, keyup=True))


_NAMED = {
    "enter": VK_RETURN,
    "home": VK_HOME,
    "up": VK_UP,
    "down": VK_DOWN,
    "esc": VK_ESCAPE,
}


def press_named(
    name: str, profile_hint: str | None = None, site: str | None = None
) -> None:
    """Press one navigation key at the OS level (menus, pickers)."""
    vk = _NAMED.get(name)
    if vk is None:
        raise ValueError(f"unknown key: {name!r}")
    if not foreground_is_browser(profile_hint, site):
        raise NotFocused(
            f"refusing to press {name}: foreground is {foreground_title()!r}"
        )
    _send(_key(vk), _key(vk, keyup=True))


def press_shift_enter(profile_hint: str | None = None, site: str | None = None) -> None:
    if not foreground_is_browser(profile_hint, site):
        raise NotFocused(
            f"refusing to press Shift+Enter: foreground is {foreground_title()!r}"
        )
    _send(
        _key(VK_SHIFT),
        _key(VK_RETURN),
        _key(VK_RETURN, keyup=True),
        _key(VK_SHIFT, keyup=True),
    )


def select_all_and_clear(
    profile_hint: str | None = None, site: str | None = None
) -> None:
    if _typing_cancelled.is_set():
        raise NotFocused("typing was cancelled")
    if not foreground_is_browser(profile_hint, site):
        raise NotFocused(
            f"refusing to clear the composer: foreground is {foreground_title()!r}"
        )
    _send(
        _key(VK_CONTROL),
        _key(VK_A),
        _key(VK_A, keyup=True),
        _key(VK_CONTROL, keyup=True),
    )
    time.sleep(0.05)
    _send(_key(0x08), _key(0x08, keyup=True))  # Backspace


def type_text(
    text: str,
    min_ms: float = 9,
    max_ms: float = 26,
    profile_hint: str | None = None,
    site: str | None = None,
) -> None:
    """Type `text` as real keyboard input. Newlines become Shift+Enter."""
    for ch in text:
        if _typing_cancelled.is_set():
            raise NotFocused("typing was cancelled")
        if not foreground_is_browser(profile_hint, site):
            raise NotFocused(
                f"refusing to type: foreground window is {foreground_title()!r}"
            )
        if ch == "\n":
            press_shift_enter(profile_hint, site)
        else:
            _send(*_unicode(ch))
        time.sleep(random.uniform(min_ms, max_ms) / 1000.0)
