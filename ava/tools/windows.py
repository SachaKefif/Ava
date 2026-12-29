import ctypes
import os
import subprocess
import time
import winreg
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

import psutil
import pythoncom
import win32con as wc
import win32gui
import win32process
from pydantic import Field

from ..intents import app_name
from ..permissions import normal, sensitive
from ..registry import Evidence, Failure, Text
from . import apps

SYSTEM = Path(os.environ["SystemRoot"]) / "System32"


def windows():
    data = []

    def visitor(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd):
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            try:
                exe = Path(psutil.Process(pid).name()).stem
                if pid != os.getpid() and exe.lower() not in (
                    "shellexperiencehost",
                    "textinputhost",
                    "searchhost",
                ):
                    data.append((hwnd, exe, win32gui.GetWindowText(hwnd)))
            except psutil.Error:
                pass
        return True

    win32gui.EnumWindows(visitor, None)
    return data


def find_window(name):
    target = normal(name)
    target = app_name(target)
    exe = {
        "visual studio code": "code",
        "opera": "opera",
        "explorateur de fichiers": "explorer",
        "calculatrice": "calculatorapp",
    }.get(target, target)
    for h, process, title in windows():
        if (
            normal(process) == exe
            or normal(title) == target
            or (target == "calculatrice" and normal(title) == "calculator")
        ):
            return h
    raise Failure("Fenêtre introuvable.")


def gpu():
    path = SYSTEM / "nvidia-smi.exe"
    if path.exists():
        return subprocess.check_output(
            [str(path), "--query-gpu=name,memory.free,memory.total", "--format=csv,noheader"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=4,
            text=True,
        ).strip()
    key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    cards = []
    for i in range(12):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key + f"\\{i:04}") as k:
                cards.append(winreg.QueryValueEx(k, "DriverDesc")[0])
        except OSError:
            pass
    if not cards:
        raise Failure("GPU non identifié.")
    return ", ".join(cards)


def install(reg):
    @reg.tool()
    def ouvrir_application(nom: Text):
        """Lancer ou restaurer une application par son nom exact. Si incertain, consulter applications avant. Aucun chemin ou argument."""
        pythoncom.CoInitialize()
        try:
            return apps.launch(nom, reg.checkpoint)
        finally:
            pythoncom.CoUninitialize()

    @reg.tool(private=True)
    def applications(
        installees: bool = False,
        filtre: Annotated[str, Field(max_length=60)] = "",
        page: Annotated[int, Field(ge=1, le=500)] = 1,
    ):
        """Lister les programmes ouverts (par défaut) ou installés (installees=true). Filtre partiel facultatif. Pages de 30 noms dès 1. Utiliser avant de cibler une application inconnue."""
        if installees:
            pythoncom.CoInitialize()
            try:
                names = {
                    v.title
                    for v in apps.catalog(refresh=True).values()
                    if not apps.DENY.search(normal(v.title + " " + v.target))
                }
            finally:
                pythoncom.CoUninitialize()
        else:
            names = {x[1] for x in windows()}
        names = sorted(n for n in names if normal(filtre) in normal(n) and not sensitive(n))
        offset = (page - 1) * 30
        shown = [n[:80] for n in names[offset : offset + 30]]
        return Evidence(
            ", ".join(names) or "Aucune application trouvée.",
            {"noms": shown, "total": len(names), "suite": offset + 30 < len(names)},
        )

    @reg.tool()
    def fenetre(nom: Text, action: Literal["activer", "minimiser", "maximiser"]):
        """Basculer vers une fenêtre ou modifier sa taille."""
        h = find_window(nom)
        win32gui.ShowWindow(
            h, {"activer": wc.SW_RESTORE, "minimiser": wc.SW_MINIMIZE, "maximiser": wc.SW_MAXIMIZE}[action]
        )
        if action == "activer":
            win32gui.SetForegroundWindow(h)
            if win32gui.GetForegroundWindow() != h:
                raise Failure("Windows a refusé le premier plan.")
        return "Commande de fenêtre transmise."

    @reg.tool()
    def fermer(nom: Text):
        """Demander la fermeture normale d'une fenêtre."""
        win32gui.PostMessage(find_window(nom), wc.WM_CLOSE, 0, 0)
        return "Fermeture demandée. Vérifiez les documents non enregistrés."

    @reg.tool(parallel=True)
    def systeme(info: Literal["batterie", "cpu", "gpu", "ram", "disques", "heure", "etat"] = "etat"):
        """Lire batterie, processeur, carte graphique, RAM, stockage ou date et heure."""
        if info == "heure":
            return datetime.now().strftime("Le %d/%m/%Y à %H h %M.")
        if info == "gpu":
            return "GPU : " + gpu()
        if info == "disques":
            return "\n".join(
                f"{p.device} {psutil.disk_usage(p.mountpoint).free / 2**30:.1f} Gio libres"
                for p in psutil.disk_partitions()
                if "fixed" in p.opts
            )
        parts = []
        if info in ("batterie", "etat"):
            b = psutil.sensors_battery()
            parts.append(
                f"Batterie à {b.percent:.0f} %, " + ("sur secteur." if b.power_plugged else "sur batterie.")
                if b
                else "Batterie non détectée."
            )
        if info in ("cpu", "etat"):
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as k:
                cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
            parts.append(f"{cpu}, charge {psutil.cpu_percent(0.1):.0f} %.")
        if info in ("ram", "etat"):
            mem = psutil.virtual_memory()
            parts.append(f"Mémoire : {mem.percent:.0f} % de {mem.total / 2**30:.1f} Gio.")
        return " ".join(parts)

    @reg.tool()
    def alimentation(action: Literal["verrouiller", "veille", "arreter", "redemarrer"]):
        """Verrouiller, suspendre, éteindre ou redémarrer Windows."""
        if action == "verrouiller":
            if not ctypes.windll.user32.LockWorkStation():
                raise Failure("Verrouillage refusé.")
        elif action == "veille":
            if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
                raise Failure("Mise en veille refusée.")
        else:
            subprocess.run(
                [str(SYSTEM / "shutdown.exe"), "/s" if action == "arreter" else "/r", "/t", "0"],
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        return "Demande transmise à Windows."

    @reg.tool(private=True)
    def capture():
        """Enregistrer une capture d'écran locale sur demande."""
        from PIL import ImageGrab

        from ..config import DATA

        path = DATA / "Captures" / f"Ava-{time.time_ns()}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        im = ImageGrab.grab(all_screens=True)
        reg.checkpoint()
        with path.open("xb") as f:
            im.save(f, format="PNG")
        return "Capture enregistrée : " + str(path)

    @reg.tool(private=True)
    def presse_papiers(texte: str = ""):
        """Copier du texte ou, sans texte, lire le presse-papiers."""
        import win32clipboard as cb

        cb.OpenClipboard()
        try:
            if texte:
                cb.EmptyClipboard()
                cb.SetClipboardText(texte, wc.CF_UNICODETEXT)
                return "Texte copié."
            if not cb.IsClipboardFormatAvailable(wc.CF_UNICODETEXT):
                raise Failure("Aucun texte.")
            return cb.GetClipboardData(wc.CF_UNICODETEXT)[:3000] or "Presse-papiers vide."
        finally:
            cb.CloseClipboard()
