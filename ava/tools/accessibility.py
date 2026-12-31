"""Bounded UI Automation capabilities for one request. No global input or unrestricted keys."""

import os
import re
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated, Literal

import psutil
import pythoncom
import win32gui
import win32process
from pydantic import Field

from ..permissions import normal, sensitive
from ..registry import Evidence, Failure, Text
from . import apps, windows

BLOCK = re.compile(
    r"cmd\b|run\b|executer|execut(e|ion)|debug|macro|script|shell|terminal|administrateur|mot de passe|password|credential|connexion|sign in|permission|elevat|autoriser|installer|purchase|payer|acheter|envoyer|publier|supprimer|effacer|formater|shutdown|arreter|redemarrer|verrouiller|fermer|quitter|delete|send\b|close\b|sauvegarder|enregistrer|save\b|coller|paste"
)
PATTERNS = {"activer": "Invoke", "basculer": "Toggle", "selectionner": "SelectionItem"}
ROLES = {
    50003: "liste déroulante",
    50004: "champ",
    50020: "texte",
    50015: "curseur",
    50008: "liste",
    50014: "barre",
    50000: "bouton",
    50002: "case",
    50007: "élément",
    50011: "menu",
    50013: "option",
    50019: "onglet",
    50024: "arbre",
    50031: "bouton",
}


@dataclass(frozen=True)
class Target:
    hwnd: int
    pid: int
    created: float
    process: str
    title: str
    runtime: tuple
    role: str
    label: str
    actions: tuple
    expires: float
    rect: tuple = ()
    state: str = ""
    native: int = 0


def identity(hwnd):
    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        raise Failure("Fenêtre absente ou réduite.")
    pid = apps.window_pid(hwnd)
    proc = psutil.Process(pid)
    name = proc.name()
    title = win32gui.GetWindowText(hwnd)
    if (
        pid == os.getpid()
        or apps.DENY.search(normal(name + " " + title))
        or sensitive(title)
        or re.search(
            r"^(?:ava|cmd|conhost|consent|mmc|regedit|wt|devenv|code|node|taskmgr|credentialuibroker|rundll32|explorer)\.exe$",
            name,
            re.I,
        )
    ):
        raise PermissionError("Fenêtre protégée.")
    return hwnd, pid, proc.create_time(), name, title


@contextmanager
def automation():
    import comtypes.client as client

    pythoncom.CoInitialize()
    try:
        try:
            from comtypes.gen import UIAutomationClient as u
        except ImportError:
            u = client.GetModule("UIAutomationCore.dll")
        yield u, client.CreateObject(u.CUIAutomation, interface=u.IUIAutomation)
    finally:
        pythoncom.CoUninitialize()


def pattern(u, element, action):
    kind = "ExpandCollapse" if action in ("developper", "replier") else PATTERNS[action]
    obj = element.GetCurrentPattern(getattr(u, "UIA_" + kind + "PatternId"))
    if obj:
        return obj.QueryInterface(getattr(u, "IUIAutomation" + kind + "Pattern"))


def controls(u, api, identity_tuple, check):
    hwnd, pid, *_ = identity_tuple
    walker = api.ControlViewWalker
    stack = [(api.ElementFromHandle(hwnd), 0)]
    visited = 0
    expires = time.monotonic() + 120
    while stack and visited < 300:
        check()
        element, depth = stack.pop()
        visited += 1
        if depth:
            sibling = walker.GetNextSiblingElement(element)
            if sibling:
                stack.append((sibling, depth))
        if (
            element.CurrentProcessId != pid
            or element.CurrentIsPassword
            or element.CurrentControlType == 50037
        ):
            continue
        if depth < 12:
            child = walker.GetFirstChildElement(element)
            if child:
                stack.append((child, depth + 1))
        role = ROLES.get(element.CurrentControlType)
        if not role or not element.CurrentIsEnabled or element.CurrentIsOffscreen:
            continue
        label = " ".join((element.CurrentName or "").split())
        if not label or len(label) > 72 or sensitive(label) or BLOCK.search(normal(label)):
            continue
        patterns = {k: pattern(u, element, k) if role != "champ" else None for k in PATTERNS}
        actions = [k for k, v in patterns.items() if v]
        state = ""
        expand = (
            pattern(u, element, "developper")
            if role in {"arbre", "menu", "liste déroulante", "élément"}
            else None
        )
        if expand and (position := expand.CurrentExpandCollapseState) in (0, 1, 2):
            actions.append("developper" if position == 0 else "replier")
            state = "replié" if position == 0 else "développé"
        elif patterns["basculer"]:
            state = ("décoché", "coché", "mixte")[patterns["basculer"].CurrentToggleState]
        elif patterns["selectionner"]:
            state = "sélectionné" if patterns["selectionner"].CurrentIsSelected else "non sélectionné"
        elif role == "curseur":
            state = str(element.GetCurrentPropertyValue(u.UIA_RangeValueValuePropertyId))[:20]
        runtime = tuple(element.GetRuntimeId() or ())
        rect = element.CurrentBoundingRectangle
        box = (rect.left, rect.top, rect.right, rect.bottom)
        native = element.CurrentNativeWindowHandle
        if native and win32gui.IsChild(hwnd, native):
            cls = win32gui.GetClassName(native).casefold()
            if role == "champ" and (cls == "edit" or cls.startswith(("windowsforms10.edit.", "richedit"))):
                actions.extend(["tout_selectionner", "debut_texte", "fin_texte"])
            if "button" in cls and actions and role in ("bouton", "case", "option"):
                actions.append("cliquer")
            if (
                cls in ("msctls_trackbar32", "listbox")
                or cls.startswith(("windowsforms10.msctls_trackbar32.", "windowsforms10.listbox."))
            ) and role in ("curseur", "liste"):
                # Some WinForms providers always expose zero for RangeValue.
                import win32con as wc

                message = wc.WM_USER if role == "curseur" else wc.LB_GETCURSEL
                _, position = win32gui.SendMessageTimeout(native, message, 0, 0, wc.SMTO_ABORTIFHUNG, 500)
                state = str(position)
                actions.extend(["gauche", "droite", "haut", "bas"])
        if runtime:
            yield (
                Target(*identity_tuple, runtime, role, label, tuple(actions), expires, box, state, native),
                element,
            )


def resolve(scope, args):
    if args["reference"] in scope.get("used", set()):
        raise PermissionError("Contrôle déjà actionné pendant cet objectif.")
    target = scope.get("controls", {}).get(args["reference"])
    if not target or target.expires < time.monotonic() or args["action"] not in target.actions:
        raise Failure("Contrôle invalide ou expiré. Inspectez à nouveau la fenêtre.")
    return target


def describe(scope, args):
    t = resolve(scope, args)
    return dict(
        application=t.process,
        fenetre=t.title,
        controle=t.label,
        type=t.role,
        action=args["action"],
        position=t.rect,
        etat=t.state,
        pid=t.pid,
        reference=args["reference"],
    )


def dispatch(u, element, t, action):
    if action in ("developper", "replier"):
        control = pattern(u, element, action)
        if not control:
            raise Failure("Déploiement indisponible.")
        if action == "developper":
            control.Expand()
        else:
            control.Collapse()
        return
    if action in PATTERNS:
        control = pattern(u, element, action)
        if not control:
            raise Failure("Interaction indisponible.")
        getattr(control, {"activer": "Invoke", "basculer": "Toggle", "selectionner": "Select"}[action])()
        return
    import win32api
    import win32con as wc

    h = t.native
    if not h or not win32gui.IsChild(t.hwnd, h) or win32process.GetWindowThreadProcessId(h)[1] != t.pid:
        raise PermissionError("Cible d’entrée invalide.")

    def send(msg, key, pt):
        win32gui.SendMessageTimeout(h, msg, key, pt, wc.SMTO_ABORTIFHUNG, 500)

    if action == "cliquer":
        x0, top, r, b = t.rect
        point = ((x0 + r) // 2, (top + b) // 2)
        if win32gui.WindowFromPoint(point) != h:
            raise Failure("Contrôle masqué.")
        pos = win32api.MAKELONG(*win32gui.ScreenToClient(h, point))
        send(wc.WM_LBUTTONDOWN, wc.MK_LBUTTON, pos)
        send(wc.WM_LBUTTONUP, 0, pos)
    else:
        key = {"gauche": wc.VK_LEFT, "droite": wc.VK_RIGHT, "bas": wc.VK_DOWN, "haut": wc.VK_UP}[action]
        send(wc.WM_KEYDOWN, key, 1)
        send(wc.WM_KEYUP, key, 0)


def snapshot(reg, ident, filtre="", zone="tout", reference=""):
    scope = reg.local.scope
    refs = scope.setdefault("refs", {})
    choices = {}
    left, top, right, bottom = win32gui.GetWindowRect(ident[0])
    with automation() as (u, api):
        for t, _ in controls(u, api, ident, reg.checkpoint):
            if normal(filtre) not in normal(t.label):
                continue
            x0, y, r, b = t.rect
            if not {
                "tout": True,
                "gauche": x0 + r < left + right,
                "droite": x0 + r >= left + right,
                "haut": y + b < top + bottom,
                "bas": y + b >= top + bottom,
            }[zone]:
                continue
            key = refs.setdefault((ident[:3], t.runtime, t.label, t.role), secrets.token_hex(4))
            if reference and reference != key:
                continue
            choices[key] = t
            if len(choices) >= 20:
                break
    scope["controls"] = choices
    return [
        {
            "reference": k,
            "nom": t.label,
            "type": t.role,
            "etat": t.state,
            "rectangle": t.rect,
            "actions": list(t.actions),
        }
        for k, t in choices.items()
    ]


def install(reg):
    @reg.tool(private=True)
    def observer_bureau():
        """Voir les fenêtres, leurs titres, processus, premier plan et réduction. Pour les contrôles utiliser inspecter_interface."""
        fg = win32gui.GetForegroundWindow()
        rows = [
            dict(application=exe, titre=title[:90], active=h == fg, reduite=bool(win32gui.IsIconic(h)))
            for h, exe, title in windows.windows()
            if reg.policy.visible(h)
            and not sensitive(title)
            and not apps.DENY.search(normal(exe + " " + title))
        ][:18]
        return Evidence(", ".join(r["titre"] for r in rows) or "Aucune fenêtre.", {"fenetres": rows})

    @reg.tool(private=True)
    def inspecter_interface(
        application: Text,
        filtre: Annotated[str, Field(max_length=60)] = "",
        zone: Literal["tout", "gauche", "droite", "haut", "bas"] = "tout",
        reference: str = "",
    ):
        """Lire les contrôles d’une fenêtre par titre exact ou processus. État, rectangle gauche/haut/droite/bas et références pour agir_controle. Inspection complète par défaut, filtre de nom, zone ou référence facultatifs."""
        ident = identity(reg.local.binding["hwnd"])
        if not reg.policy.visible(ident[0]):
            raise PermissionError("Hors périmètre.")
        rows = snapshot(reg, ident, filtre, zone, reference)
        return Evidence(
            ", ".join(r["nom"] + " " + r["etat"] for r in rows) or "Aucun contrôle compatible.",
            {"controles": rows},
        )

    @reg.tool(private=True)
    def agir_controle(
        reference: Annotated[
            str, Field(pattern=r"^[a-f0-9]{8}$", description="Référence exacte de la dernière inspection")
        ],
        action: Literal[
            "activer",
            "basculer",
            "selectionner",
            "cliquer",
            "gauche",
            "droite",
            "haut",
            "bas",
            "developper",
            "replier",
            "tout_selectionner",
            "debut_texte",
            "fin_texte",
        ],
    ):
        """Une action proposée par le contrôle observé. basculer inverse une case, activer invoque un bouton. Clic ou flèche seulement si proposés. Retourne le nouvel état. Confirmation requise."""
        scope = reg.local.scope
        t = resolve(scope, dict(reference=reference, action=action))
        scope.pop("controls")
        with automation() as (u, api):
            for actual, element in controls(u, api, identity(t.hwnd), reg.checkpoint):
                if actual.runtime != t.runtime:
                    continue
                from dataclasses import replace

                if replace(actual, expires=t.expires) != t or time.monotonic() > t.expires:
                    raise Failure("Contrôle modifié, inspectez à nouveau.")
                reg.checkpoint()
                scope.setdefault("used", set()).add(reference)
                if t.role == "champ":
                    from .editing import selection

                    return selection(
                        t,
                        {
                            "tout_selectionner": "Ctrl+A",
                            "debut_texte": "Ctrl+Début",
                            "fin_texte": "Ctrl+Fin",
                        }[action],
                    )
                dispatch(u, element, t, action)
                break
            else:
                raise Failure("Cible disparue. Nouvelle inspection nécessaire.")
        for delay in (0.06, 0.18, 0.36):
            time.sleep(delay)
            reg.checkpoint()
            if not win32gui.IsWindow(t.hwnd):
                break
            current = identity(t.hwnd)
            if current[:3] != (t.hwnd, t.pid, t.created):
                break
            rows = snapshot(reg, current)
            updated = scope["controls"].get(reference)
            if updated and updated.state and updated.state != t.state:
                return Evidence(
                    t.label + " · " + updated.state + ".", {"controles": rows, "etat": updated.state}
                )
            if current[4] != t.title and not t.state:
                return Evidence(
                    "Titre modifié · " + current[4][:90], {"titre": current[4][:90], "controles": rows}
                )
        from ..registry import Unverified

        raise Unverified("Interaction transmise, effet non vérifié. Réinspectez la fenêtre.")
