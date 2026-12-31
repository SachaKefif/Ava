"""Édition ciblée, sans clavier global, presse-papiers ni validation de formulaire."""

from typing import Literal

import win32con as wc
import win32gui
import win32process

from ..permissions import normal, sensitive
from ..registry import Failure, Text, Unverified
from .accessibility import automation, controls, identity
from .browser import BROWSERS


def editable(u, api, ident, champ, checkpoint):
    if ident[3].casefold().removesuffix(".exe") in BROWSERS:
        raise PermissionError("Saisie désactivée dans les navigateurs.")
    candidates = []
    for target, node in controls(u, api, ident, checkpoint):
        if target.role != "champ" or (champ and normal(target.label) != normal(champ)):
            continue
        if not node.CurrentIsKeyboardFocusable or node.CurrentIsPassword:
            continue
        pattern = node.GetCurrentPattern(u.UIA_ValuePatternId)
        if not pattern:
            continue
        value = pattern.QueryInterface(u.IUIAutomationValuePattern)
        if not value.CurrentIsReadOnly:
            candidates.append((target, node, value))
    if len(candidates) != 1:
        raise Failure("Précisez le libellé d’un seul champ de texte accessible.")
    return candidates[0]


def selection(target, touches):
    """Les commandes de sélection sont adressées au contrôle Win32, jamais au bureau."""
    h = target.native
    if (
        not h
        or not win32gui.IsChild(target.hwnd, h)
        or win32process.GetWindowThreadProcessId(h)[1] != target.pid
    ):
        raise Failure("Ce champ ne permet pas de raccourcis ciblés.")
    cls = win32gui.GetClassName(h).casefold()
    if cls != "edit" and not cls.startswith(("windowsforms10.edit.", "richedit")):
        raise Failure("Contrôle de texte incompatible.")

    def send(msg, a=0, b=0):
        return win32gui.SendMessageTimeout(h, msg, a, b, wc.SMTO_ABORTIFHUNG, 500)[1]

    length = send(wc.WM_GETTEXTLENGTH)
    if not length:
        raise Failure("Champ vide.")
    if not 0 <= length < 65535:
        raise Failure("Texte trop long pour vérifier la sélection.")
    start = length if touches == "Ctrl+Fin" else 0
    end = 0 if touches == "Ctrl+Début" else length
    send(wc.EM_SETSEL, start, end)
    if send(wc.EM_GETSEL) & 0xFFFFFFFF != (end << 16) | start:
        raise Unverified("Sélection non confirmée.")
    return "Texte sélectionné." if touches == "Ctrl+A" else "Curseur déplacé."


def preview(binding, args):
    ident = identity(binding["hwnd"])
    with automation() as (u, api):
        target, _, _ = editable(u, api, ident, args["champ"], lambda: None)
    return {**binding, **args, "champ": target.label, "controle": target.runtime}


def install(reg):
    def edit(champ, texte=None, remplacer=False, touches=None):
        h = reg.local.binding["hwnd"]
        ident = identity(h)
        with automation() as (u, api):
            target, node, value = editable(u, api, ident, champ, reg.checkpoint)
            reg.checkpoint()
            if (
                target.runtime != reg.local.approved["controle"]
                or identity(h) != ident
                or node.CurrentIsPassword
                or not reg.policy.visible(h)
            ):
                raise PermissionError("Champ modifié ou protégé.")
            if touches:
                return selection(target, touches)
            before = value.CurrentValue or ""
            if sensitive(before) or len(before) > 4096:
                raise PermissionError("Champ protégé ou trop long.")
            after = texte if remplacer else before + texte
            reg.checkpoint()
            if (value.CurrentValue or "") != before:
                raise Failure("Contenu modifié pendant la saisie.")
            value.SetValue(after)
            if value.CurrentValue != after:
                raise Unverified("Saisie non confirmée.")
            return "Texte saisi."

    @reg.tool(private=True)
    def saisir(application: Text, texte: Text, champ: str = "", remplacer: bool = False):
        """Écrire du texte brut sans valider. application obligatoire = nom du logiciel ou titre de fenêtre. texte obligatoire = contenu à écrire. champ = libellé facultatif. Ajouter à la fin par défaut. Remplacer seulement sur demande explicite."""
        return edit(champ, texte, remplacer)

    @reg.tool(private=True)
    def raccourci(application: Text, touches: Literal["Ctrl+A", "Ctrl+Début", "Ctrl+Fin"], champ: str = ""):
        """application obligatoire = nom du logiciel ou titre de fenêtre. Dans un champ Windows, sélectionner tout le texte ou placer le curseur au début ou à la fin. Champ facultatif s’il est unique."""
        return edit(champ, touches=touches)
