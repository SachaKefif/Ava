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
from pydantic import Field

from ..permissions import normal, sensitive
from ..permissions import normal as app_name
from ..registry import Evidence, Failure, Text
from ..verification import Unverified, wait_for
from . import apps

SYSTEM = Path(os.environ["SystemRoot"]) / "System32"


def windows():
    data = []

    def visitor(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) and not apps.cloaked(hwnd):
            pid = apps.window_pid(hwnd)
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
    available = windows()
    matches = [h for h, _, title in available if normal(title) == target] or [
        h for h, process, _ in available if normal(process) == exe
    ]
    if not matches and len(target) >= 3:
        matches = [
            h
            for h, process, title in available
            if normal(title).startswith(target + " ") or normal(process) == target.removesuffix(".exe")
        ]
    if not matches and len(target) >= 3:
        pythoncom.CoInitialize()
        try:
            try:
                item = apps.resolve(name)
            except (Failure, PermissionError):
                item = None
            if item and "!" in item.target:
                matches = [
                    h for h, _, _ in available if apps.process_app_id(apps.window_pid(h)) == item.target
                ]
        finally:
            pythoncom.CoUninitialize()
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise Failure("Plusieurs fenêtres. Précisez le titre exact.")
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
    def bind_app(args):
        pythoncom.CoInitialize()
        try:
            app = apps.resolve(args["nom"])
            return args, {**args, "application": app.title, "cible": app.target}
        finally:
            pythoncom.CoUninitialize()

    reg.prepare["ouvrir_application"] = bind_app

    @reg.tool()
    def ouvrir_application(nom: Text):
        """Lancer ou restaurer directement l’application ou le jeu nommé. Résolution automatique du nom."""
        pythoncom.CoInitialize()
        try:
            if apps.resolve(nom).target != reg.local.approved["cible"]:
                raise PermissionError("Application modifiée depuis la confirmation.")
            return apps.launch(nom, reg.checkpoint)
        finally:
            pythoncom.CoUninitialize()

    @reg.tool(private=True)
    def applications(
        installees: bool = False,
        filtre: Annotated[str, Field(max_length=60)] = "",
        page: Annotated[int, Field(ge=1, le=500)] = 1,
    ):
        """Lister les programmes ouverts (par défaut) ou installés (installees=true). Filtre partiel facultatif. Pages de 30 noms dès 1. Uniquement pour un inventaire demandé ou un nom manquant."""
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
        h = reg.local.binding["hwnd"]
        reg.checkpoint()
        win32gui.ShowWindow(
            h, {"activer": wc.SW_RESTORE, "minimiser": wc.SW_MINIMIZE, "maximiser": wc.SW_MAXIMIZE}[action]
        )
        if action == "activer":
            win32gui.SetForegroundWindow(h)
            if win32gui.GetForegroundWindow() != h:
                raise Failure("Windows a refusé le premier plan.")
        elif action == "minimiser" and not win32gui.IsIconic(h):
            raise Unverified("Réduction non confirmée.")
        elif action == "maximiser" and win32gui.GetWindowPlacement(h)[1] != wc.SW_SHOWMAXIMIZED:
            raise Unverified("Agrandissement non confirmé.")
        return "État de la fenêtre vérifié."

    @reg.tool()
    def fermer(nom: Text):
        """Demander la fermeture normale d'une fenêtre."""
        h = reg.local.binding["hwnd"]
        reg.checkpoint()
        if win32gui.IsIconic(h) and win32gui.GetClassName(h) == "ApplicationFrameWindow":
            # A suspended Store app can ignore WM_CLOSE until Windows resumes it.
            win32gui.ShowWindow(h, wc.SW_RESTORE)
            time.sleep(0.45)
            reg.checkpoint()
            if win32gui.GetWindowText(h) != reg.local.binding["titre"]:
                raise Failure("Titre modifié, fermeture annulée.")
        win32gui.PostMessage(h, wc.WM_CLOSE, 0, 0)
        if not wait_for(lambda: not win32gui.IsWindow(h), reg.checkpoint, 3.0):
            raise Unverified(
                "Fermeture demandée. Fenêtre encore présente, vérifiez les documents non enregistrés."
            )
        return "Fenêtre fermée."

    @reg.tool(parallel=True)
    def systeme(info: Literal["batterie", "cpu", "gpu", "ram", "disques", "heure", "etat"] = "etat"):
        """Lire la mesure demandée. info est une chaîne simple : heure (date et heure), batterie, cpu, gpu, ram, disques ou etat."""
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
                reg.checkpoint()
                cb.EmptyClipboard()
                cb.SetClipboardText(texte, wc.CF_UNICODETEXT)
                return "Texte copié."
            if not cb.IsClipboardFormatAvailable(wc.CF_UNICODETEXT):
                raise Failure("Aucun texte.")
            return cb.GetClipboardData(wc.CF_UNICODETEXT)[:3000] or "Presse-papiers vide."
        finally:
            cb.CloseClipboard()
