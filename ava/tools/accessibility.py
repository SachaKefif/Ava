"""Bounded UI Automation capabilities for one request. No keystrokes, coordinates or arbitrary input."""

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


def identity(hwnd):
    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        raise Failure("Fenêtre absente ou réduite.")
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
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
    kind = PATTERNS[action]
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
        if element.CurrentProcessId != pid or element.CurrentIsPassword:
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
        actions = tuple(k for k in PATTERNS if pattern(u, element, k))
        runtime = tuple(element.GetRuntimeId() or ())
        if actions and runtime:
            yield Target(*identity_tuple, runtime, role, label, actions, expires), element


def resolve(scope, args):
    target = scope.get("controls", {}).get(args["reference"])
    if not target or target.expires < time.monotonic() or args["action"] not in target.actions:
        raise Failure("Contrôle invalide ou expiré. Inspectez à nouveau la fenêtre.")
    return target


def describe(scope, args):
    t = resolve(scope, args)
    return dict(
        application=t.process, fenetre=t.title, controle=t.label, type=t.role, action=args["action"]
    )


def install(reg):
    @reg.tool(private=True)
    def inspecter_interface(application: Text, filtre: Annotated[str, Field(max_length=60)] = ""):
        """Inspecter une fenêtre visible par nom ou processus. Renvoie références, libellés et actions des contrôles accessibles. Filtre partiel facultatif. Autorisation requise."""
        hwnd = windows.find_window(application)
        ident = identity(hwnd)
        matches = [
            h
            for h, exe, title in windows.windows()
            if exe.casefold() == ident[3].removesuffix(".exe").casefold() and not win32gui.IsIconic(h)
        ]
        if len(matches) > 1 and normal(application) != normal(ident[4]):
            raise Failure("Plusieurs fenêtres. Précisez le titre exact.")
        choices = {}
        with automation() as (u, api):
            for target, _ in controls(u, api, ident, reg.checkpoint):
                if normal(filtre) in normal(target.label):
                    choices[secrets.token_hex(4)] = target
                    if len(choices) == 20:
                        break
        reg.local.scope["controls"] = choices
        rows = [
            dict(reference=k, nom=t.label, type=t.role, actions=list(t.actions)) for k, t in choices.items()
        ]
        return Evidence(
            ", ".join(t.label for t in choices.values()) or "Aucun contrôle compatible.",
            {"controles": rows},
        )

    @reg.tool(private=True)
    def agir_controle(
        reference: Annotated[
            str, Field(pattern=r"^[a-f0-9]{8}$", description="Référence exacte de la dernière inspection")
        ],
        action: Literal["activer", "basculer", "selectionner"],
    ):
        """Après inspection seulement, demander une action proposée sur un contrôle. Confirmation obligatoire. Référence à usage unique."""
        scope = reg.local.scope
        t = resolve(scope, dict(reference=reference, action=action))
        scope.pop("controls")
        with automation() as (u, api):
            for actual, element in controls(u, api, identity(t.hwnd), reg.checkpoint):
                if actual.runtime != t.runtime:
                    continue
                from dataclasses import replace

                if replace(actual, expires=t.expires) != t or time.monotonic() > t.expires:
                    break
                control = pattern(u, element, action)
                reg.checkpoint()
                getattr(
                    control, {"activer": "Invoke", "basculer": "Toggle", "selectionner": "Select"}[action]
                )()
                return "Action transmise au contrôle « " + t.label + " »."
        raise Failure("La fenêtre ou le contrôle a changé. Action annulée.")
