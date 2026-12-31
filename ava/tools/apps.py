"""Resolve catalog IDs on Windows, never accept model-supplied paths or arguments."""

import os
import re
import threading
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

import psutil

from ..permissions import normal
from ..permissions import normal as app_name
from ..registry import Failure


@dataclass(frozen=True)
class App:
    title: str
    target: str
    source: str = "AppsFolder"
    executable: str = ""


# Recognize packages by registered identity even on localized Windows.
PACKAGES = {
    "spotifyab.spotifymusic_zpdnekdrzrea0!spotify": "spotify",
    "microsoft.windowscalculator_8wekyb3d8bbwe!app": "calculatrice",
    "microsoft.visualstudiocode": "visual studio code",
    "microsoft.windows.explorer": "explorateur de fichiers",
    "com.squirrel.discord.discord": "discord",
}
EXECUTABLES = {
    "spotify": "Spotify.exe",
    "calculatrice": "CalculatorApp.exe",
    "visual studio code": "Code.exe",
    "discord": "Discord.exe",
    "opera": "opera.exe",
    "explorateur de fichiers": "explorer.exe",
}
DENY = re.compile(
    r"powershell|pwsh|cmd\.exe|terminal|python|msbuild|bash|console|wsl\.exe|node\.js|registre|shell|autohotkey|rscript|command line|invite de commandes|regedit|uninstall|desinstall|command prompt|wscript|cscript|mshta|rundll32|installer|administrateur|script host|(?:^|[\\ ])(?:msiexec|regsvr32|reg|cmd|node|javaw?|wscript|schtasks|msconfig|diskpart|shutdown|mmc|control|format|bcdedit|netsh|wmic|certutil|cscript|hh|forfiles)\.exe$"
)
_lock = threading.Lock()
_catalog = {}
_expires = 0


def local_exe(value):
    """Only Windows catalog entries, never resolve a user path or a command line."""
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z]:\\[^:"<>|?*]+\.exe', value, re.I):
        return ""
    path = Path(value)
    if ".." in path.parts or DENY.search(normal(value)):
        return ""
    try:
        if path.is_file() and path.resolve() == path:
            return str(path)
    except OSError:
        pass
    return ""


def installed():
    from win32com.client import dynamic

    folder = dynamic.Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
    for item in folder.Items():
        try:
            title, ident = item.Name, item.Path
            if not title or not ident:
                continue
            try:
                link = item.ExtendedProperty("System.Link.TargetParsingPath")
            except Exception:
                link = None
            if re.fullmatch(r"[\w.!{}()+ -]+", ident):
                if not link or not DENY.search(normal(str(link))):
                    yield App(title, ident, executable=local_exe(link))
            else:
                # Shell known-folder GUIDs are not paths. Use the actual registered executable.
                exe = local_exe(ident) or local_exe(link)
                if exe and Path(ident).name.casefold() == Path(exe).name.casefold():
                    yield App(title, exe, "Windows", exe)
        except Exception:
            # One stale shortcut must not discard the entire catalog.
            continue


def catalog(refresh=False):
    global _catalog, _expires
    with _lock:
        if refresh or not _catalog or time.monotonic() >= _expires:
            found = {}
            try:
                for item in installed():
                    key = app_name(item.title)
                    known = PACKAGES.get(item.target.casefold())
                    if known:
                        found[known] = item
                    found.setdefault(key, item)
            except Exception:
                if not found and _catalog:
                    return _catalog
            _catalog = found
            _expires = time.monotonic() + 120
        return _catalog


def app_path(key):
    exe = EXECUTABLES.get(key)
    if not exe:
        return
    candidates = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(
                hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe
            ) as k:
                candidates.append(Path(os.path.expandvars(winreg.QueryValueEx(k, "")[0].strip('"'))))
        except OSError:
            continue
    for root, subdir in {
        "spotify": [("APPDATA", "Spotify")],
        "visual studio code": [
            ("LOCALAPPDATA", "Programs/Microsoft VS Code"),
            ("ProgramFiles", "Microsoft VS Code"),
        ],
        "opera": [("LOCALAPPDATA", "Programs/Opera")],
        "explorateur de fichiers": [("SystemRoot", "")],
    }.get(key, []):
        candidates.append(Path(os.environ[root]) / subdir / exe)
    for p in candidates:
        if (
            p.is_absolute()
            and not p.drive.startswith("\\")
            and p.name.lower() == exe.lower()
            and p.is_file()
        ):
            return App(p.stem, str(p), "App Paths", str(p))


def resolve(name):
    key = app_name(name)
    if not key or len(key) > 100 or re.search(r'[\\/:<>|";]', key):
        raise Failure("Nom d’application invalide.")
    current = catalog()
    item = current.get(key)
    if not item and current:
        current = catalog(refresh=True)
        item = current.get(key)
    if not item and len(key) >= 3:
        # Allow punctuation, vendor prefixes and spacing differences, never a fuzzy launch.
        words = re.findall(r"\w+", key)
        matches = set()
        for k, v in current.items():
            tokens = re.findall(r"\w+", k)
            if (
                words
                and (
                    "".join(words) == "".join(tokens)
                    or any(tokens[i : i + len(words)] == words for i in range(len(tokens)))
                )
                and not DENY.search(normal(v.title + " " + v.target))
            ):
                matches.add(v)
        if len(matches) == 1:
            item = matches.pop()
        elif matches:
            raise Failure("Plusieurs applications compatibles. Précisez le nom complet.")
    item = item or app_path(key)
    if not item:
        raise Failure("Application introuvable : " + name + ".")
    if DENY.search(normal(item.title + " " + item.target)):
        raise PermissionError("Utilitaire système bloqué.")
    return item


def activate_package(ident):
    from ctypes import POINTER, c_ulong, c_wchar_p

    from comtypes import CLSCTX_LOCAL_SERVER, COMMETHOD, GUID, HRESULT, CoCreateInstance, IUnknown

    class Activation(IUnknown):
        _iid_ = GUID("{2e941141-7f97-4756-ba1d-9decde894a3d}")
        _methods_ = [
            COMMETHOD(
                [],
                HRESULT,
                "ActivateApplication",
                (["in"], c_wchar_p, "appUserModelId"),
                (["in"], c_wchar_p, "arguments"),
                (["in"], c_ulong, "options"),
                (["out"], POINTER(c_ulong), "processId"),
            )
        ]

    manager = CoCreateInstance(
        GUID("{45BA127D-10A8-46EA-8AB7-56EA9078943C}"), interface=Activation, clsctx=CLSCTX_LOCAL_SERVER
    )
    return manager.ActivateApplication(ident, None, 0)


def process_app_id(pid):
    import ctypes as ct

    import win32api
    import win32con

    try:
        h = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        try:
            buf = ct.create_unicode_buffer(256)
            length = ct.c_uint32(len(buf))
            if (
                ct.windll.kernel32.GetApplicationUserModelId(ct.c_void_p(int(h)), ct.byref(length), buf)
                == 0
            ):
                return buf.value
        finally:
            h.Close()
    except Exception:
        pass
    return ""


def cloaked(hwnd):
    import ctypes as ct

    hidden = ct.c_uint32()
    return ct.windll.dwmapi.DwmGetWindowAttribute(ct.c_void_p(hwnd), 14, ct.byref(hidden), 4) == 0 and bool(
        hidden.value
    )


def window_pid(hwnd):
    """The Store application may live in a child of a shared ApplicationFrameHost."""
    import win32gui
    import win32process

    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    if win32gui.GetClassName(hwnd) != "ApplicationFrameWindow":
        return pid
    children = set()

    def visit(h, _):
        if win32gui.GetClassName(h) == "Windows.UI.Core.CoreWindow":
            children.add(win32process.GetWindowThreadProcessId(h)[1])
        return True

    win32gui.EnumChildWindows(hwnd, visit, None)
    return next(iter(children)) if len(children) == 1 else pid


def matches_process(item, pid):
    if item.executable:
        try:
            if Path(psutil.Process(pid).exe()) == Path(item.executable):
                return True
        except (OSError, psutil.Error):
            pass
    return item.source == "AppsFolder" and "!" in item.target and process_app_id(pid) == item.target


def running_window(key):
    import win32gui

    exe = EXECUTABLES.get(key)
    item = _catalog.get(key)
    matches = []

    def visit(h, _):
        if not win32gui.IsWindowVisible(h) or not win32gui.GetWindowText(h) or cloaked(h):
            return True
        try:
            pid = window_pid(h)
            proc = psutil.Process(pid).name().lower()
            if (
                (exe and proc == exe.lower())
                or (item and matches_process(item, pid))
                or (
                    not exe
                    and not (item and (item.executable or "!" in item.target))
                    and (app_name(win32gui.GetWindowText(h)) == key or normal(Path(proc).stem) == key)
                )
                or (
                    key == "calculatrice"
                    and proc == "applicationframehost.exe"
                    and app_name(win32gui.GetWindowText(h)) == key
                )
            ):
                matches.append(h)
        except (OSError, psutil.Error):
            pass
        return True

    win32gui.EnumWindows(visit, None)
    return matches[0] if matches else None


def show_existing(handle, title):
    import pywintypes
    import win32con
    import win32gui

    if win32gui.IsIconic(handle):
        win32gui.ShowWindow(handle, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(handle)
    except pywintypes.error:
        pass
    if not win32gui.IsWindowVisible(handle) or win32gui.IsIconic(handle):
        raise Failure("Fenêtre non restaurée pour " + title + ".")
    for _ in range(5):
        if win32gui.GetForegroundWindow() == handle:
            return title + " au premier plan."
        time.sleep(0.04)
    return "Fenêtre ouverte pour " + title + ". Windows a gardé une autre fenêtre au premier plan."


def launch(name, checkpoint):
    key = app_name(name)
    checkpoint()
    if DENY.search(key):
        raise PermissionError("Utilitaire système bloqué.")
    handle = running_window(key) if key in EXECUTABLES else None
    if handle:
        title = {
            "visual studio code": "Visual Studio Code",
            "explorateur de fichiers": "Explorateur de fichiers",
        }.get(key, key.capitalize())
        return show_existing(handle, title)
    item = resolve(name)
    if key not in EXECUTABLES:
        key = normal(item.title)
        handle = running_window(key)
        if handle:
            return show_existing(handle, item.title)
    checkpoint()
    pid = None
    if "!" in item.target and item.source == "AppsFolder":
        try:
            pid = activate_package(item.target)
        except (OSError, ImportError):
            # Some desktop packages use the shell launch contract.
            pass
    if item.source == "Windows" and not local_exe(item.target):
        raise Failure("Programme déplacé ou indisponible.")
    if not pid:
        try:
            checkpoint()
            os.startfile("shell:AppsFolder\\" + item.target if item.source == "AppsFolder" else item.target)
        except OSError as exc:
            raise Failure(f"Windows n’a pas lancé {item.title} (code {exc.winerror}).") from exc
    if item:
        # Store activation may return a transient launcher PID. Check the real window.
        for pause in (0.08, 0.15, 0.25, 0.35, 0.45, 0.6, 0.9, 1.2, 1.5):
            time.sleep(pause)
            checkpoint()
            handle = running_window(key)
            if handle:
                return show_existing(handle, item.title)
    from ..registry import Unverified

    raise Unverified("Lancement demandé pour " + item.title + ". Fenêtre non vérifiée.")


def available(name):
    """Confirm a direct launch slot against the current Windows catalog."""
    import pythoncom

    pythoncom.CoInitialize()
    try:
        try:
            resolve(name)
            return True
        except (Failure, PermissionError):
            return False
    finally:
        pythoncom.CoUninitialize()
