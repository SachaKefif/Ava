"""Use the browser's own accessibility tree. No debugger, profiles or injected keys."""

import time
from typing import Literal
from urllib.parse import urlsplit

import psutil
import win32gui
from comtypes import COMError

from ..permissions import normal, sensitive
from ..registry import Evidence, Failure, Text, Unverified
from ..verification import wait_for
from . import apps, windows
from .accessibility import automation, pattern
from .files import website

BROWSERS = {"chrome", "msedge", "opera", "brave", "firefox", "vivaldi"}
DOCUMENT, TAB, BUTTON, LINK, TEXT = 50030, 50019, 50000, 50005, 50020


def walk(api, root, stop, check, limit=450):
    """Never interpret page-generated tabs/buttons as browser chrome."""
    walker = api.ControlViewWalker
    stack = [(root, 0)]
    while stack and limit:
        check()
        node, depth = stack.pop()
        limit -= 1
        if depth:
            sibling = walker.GetNextSiblingElement(node)
            if sibling:
                stack.append((sibling, depth))
        if node.CurrentIsPassword:
            continue
        kind = node.CurrentControlType
        if depth:
            yield kind, node
        if not depth or (kind not in stop and depth < 24):
            child = walker.GetFirstChildElement(node)
            if child:
                stack.append((child, depth + 1))


def available(reg):
    return [
        (h, exe)
        for h, exe, _ in windows.windows()
        if exe.lower() in BROWSERS and reg.policy.visible(h) and not win32gui.IsIconic(h)
    ]


def tabs(reg, u, api, check, hwnd=None):
    rows = []
    for h, exe in available(reg):
        if hwnd is not None and h != hwnd:
            continue
        pid = apps.window_pid(h)
        key = (h, pid, psutil.Process(pid).create_time())
        root = api.ElementFromHandle(h)
        for kind, node in walk(api, root, {DOCUMENT, TAB}, check):
            if kind != TAB or node.CurrentProcessId != pid:
                continue
            title = " ".join((node.CurrentName or "").split())
            runtime = tuple(node.GetRuntimeId() or ())
            if not title or not runtime or sensitive(title) or len(title) > 220:
                continue
            selector = pattern(u, node, "selectionner")
            if selector:
                rows.append(
                    (
                        dict(
                            titre=title,
                            navigateur=exe,
                            actif=bool(selector.CurrentIsSelected),
                            cle=(*key, runtime),
                        ),
                        node,
                    )
                )
    return rows


def unique(rows, title):
    key = normal(title)
    exact = [r for r in rows if normal(r[0]["titre"]) == key]
    matches = exact or [r for r in rows if key and key in normal(r[0]["titre"])]
    if len(matches) != 1:
        raise Failure("Précisez le titre d’un seul onglet dans une fenêtre visible.")
    return matches[0]


def document(u, api, h, check):
    # Chromium enables renderer accessibility asynchronously on the first UIA request.
    for delay in (0, 0.12, 0.35, 0.75):
        time.sleep(delay)
        check()
        if result := visible_document(u, api, h, check):
            return result
    raise Failure("Page inaccessible. Gardez la fenêtre au premier plan sur un site HTTP ou HTTPS.")


def visible_document(u, api, h, check):
    for kind, el in walk(api, api.ElementFromHandle(h), {DOCUMENT, TAB}, check):
        if kind == DOCUMENT and not el.CurrentIsOffscreen:
            url = el.GetCurrentPropertyValue(u.UIA_ValueValuePropertyId)
            if isinstance(url, str) and url.startswith(("https://", "http://")):
                return el, website(url)


def page_window(reg, scope):
    handles = [h for h, _ in available(reg)]
    for h in (scope.get("browser"), win32gui.GetForegroundWindow()):
        if h in handles:
            return h
    if len(handles) == 1:
        return handles[0]
    raise Failure("Activez d’abord un onglet par son titre.")


def links(u, api, doc, check, text):
    for kind, el in walk(api, doc, {DOCUMENT, TAB, 50004, 50003}, check, 600):
        if kind not in (TEXT, LINK) or el.CurrentIsOffscreen:
            continue
        name = " ".join((el.CurrentName or "").split())
        if not name or sensitive(name):
            continue
        if kind == TEXT:
            if len(text) < 12:
                text.append(name[:120])
            continue
        url = el.GetCurrentPropertyValue(u.UIA_ValueValuePropertyId)
        if (
            not isinstance(url, str)
            or not url.startswith(("https://", "http://"))
            or len(url) > 512
            or sensitive(url)
        ):
            continue
        try:
            url = website(url)
        except (ValueError, Failure):
            continue
        rid = tuple(el.GetRuntimeId() or ())
        if rid and len(name) <= 120 and pattern(u, el, "activer"):
            yield (name, url, rid), el


def create_tab(reg, navigateur):
    """Use only the browser chrome outside documents, never a button supplied by the site."""
    scope = reg.local.scope
    candidates = available(reg)
    if navigateur:
        matches = [h for h, exe in candidates if normal(exe) == normal(navigateur).removesuffix(".exe")]
        if not matches:
            target = windows.find_window(navigateur)
            matches = [h for h, _ in candidates if h == target]
        if len(matches) != 1:
            raise Failure("Précisez le navigateur et laissez sa fenêtre visible.")
        h = matches[0]
    else:
        h = page_window(reg, scope)
    pid = apps.window_pid(h)
    with automation() as (u, api):

        def read_tabs():
            return tabs(reg, u, api, reg.checkpoint, h)

        before = {r["cle"] for r, _ in read_tabs()}
        root = api.ElementFromHandle(h)
        # French accessibility label and standard browser accelerator, not utterances.
        buttons = [
            node
            for kind, node in walk(api, root, {DOCUMENT, TAB}, reg.checkpoint)
            if kind == BUTTON
            and node.CurrentProcessId == pid
            and node.CurrentIsEnabled
            and not node.CurrentIsOffscreen
            and (
                normal(node.CurrentName or "") == "nouvel onglet"
                or normal(node.CurrentAcceleratorKey or "") == "ctrl+t"
            )
        ]
        if len(buttons) != 1 or not (invoke := pattern(u, buttons[0], "activer")):
            raise Failure("Commande de création d’onglet inaccessible dans ce navigateur.")
        if apps.window_pid(h) != pid or not reg.policy.visible(h):
            raise PermissionError("La fenêtre a changé.")
        reg.checkpoint()
        try:
            invoke.Invoke()
        except COMError:
            # UIA can lose its handle during a successful tab strip rebuild.
            pass

        def verified():
            try:
                rows = read_tabs()
                return len(rows) == len(before) + 1 and any(
                    r["cle"] not in before and r["actif"] for r, _ in rows
                )
            except (OSError, COMError):
                return False

        if not wait_for(verified, reg.checkpoint, 3):
            raise Unverified("Je ne peux pas confirmer la création de l’onglet.")
        scope["browser"] = h
        scope.pop("links", None)
        apps.show_existing(h, "Navigateur")
        return "Nouvel onglet ouvert."


def install(reg):
    @reg.tool()
    def creer_onglet(navigateur: str | None = None):
        """Créer et sélectionner un nouvel onglet vide. Omettre navigateur sauf si nommé. Aucun titre ni adresse requis."""
        return create_tab(reg, navigateur)

    @reg.tool(private=True)
    def onglets():
        """Lister les titres et l’onglet sélectionné de chaque navigateur visible."""
        with automation() as (u, api):
            rows = [
                {k: v for k, v in row.items() if k != "cle"} for row, _ in tabs(reg, u, api, reg.checkpoint)
            ][:30]
        return Evidence(
            "\n".join(("• " if r["actif"] else "") + r["titre"] for r in rows)
            or "Aucun onglet accessible.",
            {"onglets": rows},
        )

    def prepare(args):
        with automation() as (u, api):
            row, _ = unique(tabs(reg, u, api, lambda: None), args["titre"])
        return args, {**args, **row}

    reg.prepare["onglet"] = prepare

    @reg.tool(private=True)
    def onglet(titre: Text, action: Literal["activer", "fermer"] = "activer"):
        """Sélectionner ou fermer un onglet existant par titre même partiel, unique. Pas besoin de lister avant."""
        expected = reg.local.approved
        h = expected["cle"][0]
        with automation() as (u, api):

            def current():
                return tabs(reg, u, api, reg.checkpoint, h)

            row, node = unique(current(), titre)
            if row != {k: expected[k] for k in row}:
                raise PermissionError("Onglet modifié depuis la sélection.")
            reg.checkpoint()
            if action == "activer":
                pattern(u, node, "selectionner").Select()
            else:
                close = [
                    el
                    for kind, el in walk(api, node, {DOCUMENT, TAB}, reg.checkpoint, 15)
                    if kind == BUTTON and normal(el.CurrentName or "") in ("fermer", "fermer l'onglet")
                ]
                if len(close) != 1 or not (invoke := pattern(u, close[0], "activer")):
                    raise Failure("Fermeture d’onglet indisponible.")
                reg.checkpoint()
                invoke.Invoke()

            def verified():
                if not win32gui.IsWindow(h):
                    return action == "fermer"
                try:
                    rows = current()
                except (COMError, OSError):
                    # The tab strip may rebuild while a close animation is in progress.
                    return False
                if not rows:
                    return False
                found = [r for r, _ in rows if r["cle"] == row["cle"]]
                if action == "fermer":
                    return not found and all(r["titre"] != row["titre"] for r, _ in rows)
                return any(r["actif"] for r in found)

            if not wait_for(verified, reg.checkpoint, 2):
                raise Unverified("Changement d’onglet non confirmé.")
            if action == "activer":
                reg.local.scope["browser"] = h
                apps.show_existing(h, row["navigateur"])
            reg.local.scope.pop("links", None)
            status = "sélectionné" if action == "activer" else "fermé"
            return Evidence(f"Onglet {status} · " + row["titre"], {"action": action})

    @reg.tool(private=True)
    def page_web():
        """Lire le texte ou trouver un lien dans la page active, uniquement si son contenu est demandé. Ne sélectionne jamais un onglet."""
        h = reg.local.approved["hwnd"]
        if page_preview(reg, {"browser": h}) != reg.local.approved:
            raise PermissionError("Onglet modifié depuis la confirmation.")
        with automation() as (u, api):
            doc, url = document(u, api, h, reg.checkpoint)
            reg.local.scope["browser"] = h
            text = []
            choices = []
            for key, _ in links(u, api, doc, reg.checkpoint, text):
                choices.append(key)
                if len(choices) >= 16:
                    break
            if not text and not choices:
                raise Failure("Aucun texte ou lien visible sur cette page.")
            reg.local.scope["links"] = (h, url, tuple(doc.GetRuntimeId()), choices, time.monotonic() + 90)
            names = [k[0] for k in choices]
            host = urlsplit(url).hostname
            return Evidence("\n".join([host, *text, *names]), dict(site=host, texte=text, liens=names))

    @reg.tool(private=True)
    def suivre_lien(titre: Text):
        """Activer un lien visible par son libellé exact après page_web. Vérifie la destination."""
        h, source, docid, key = reg.local.approved["binding"]
        with automation() as (u, api):
            if h != page_window(reg, reg.local.scope):
                raise PermissionError("La fenêtre a changé.")
            doc, url = document(u, api, h, reg.checkpoint)
            if url != source or tuple(doc.GetRuntimeId()) != docid:
                raise PermissionError("La page a changé.")
            for candidate, el in links(u, api, doc, reg.checkpoint, []):
                if candidate == key:
                    reg.checkpoint()
                    reg.local.scope.pop("links", None)
                    pattern(u, el, "activer").Invoke()
                    break
            else:
                raise Failure("Lien disparu ou modifié.")

            def arrived():
                try:
                    _, dest = document(u, api, h, reg.checkpoint)
                    return dest != source and dest == key[1]
                except (Failure, OSError, COMError):
                    return False

            if not wait_for(arrived, reg.checkpoint, 3):
                raise Unverified("Lien activé, destination non confirmée.")
            return "Page ouverte sur " + urlsplit(key[1]).hostname + "."


def page_preview(reg, scope):
    h = page_window(reg, scope)
    title = win32gui.GetWindowText(h)
    if not title or sensitive(title):
        raise PermissionError("Onglet protégé.")
    return dict(hwnd=h, pid=apps.window_pid(h), titre=title)


def link_preview(scope, args):
    if not scope.get("links"):
        raise Failure("Lisez la page avant de choisir un lien.")
    h, url, docid, choices, expires = scope["links"]
    matches = [key for key in choices if key[0] == args["titre"]]
    if len(matches) != 1 or time.monotonic() > expires:
        raise Failure("Lien ambigu ou expiré.")
    return {
        **args,
        "destination": matches[0][1],
        "site": urlsplit(url).hostname,
        "binding": (h, url, docid, matches[0]),
    }
