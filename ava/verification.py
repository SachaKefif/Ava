"""Check concrete postconditions separately from successful API dispatch."""

import time

from .registry import Unverified


def expect(actual, target, description):
    if actual != target:
        raise Unverified(f"{description} non confirmé. Valeur observée · {actual}.")
    return actual


def wait_for(predicate, checkpoint, seconds=1.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        checkpoint()
        if predicate():
            return True
        time.sleep(0.08)
    return False


def verify_dispatch(name, args):
    # These adapters only acknowledge dispatch, not the state of the
    # destination. Do not feed a successful completion back to the planner.
    if name in {"web", "recherche_web", "recherche_catalogue_musical", "ouvrir_fichier", "alimentation"}:
        return "submitted"
    return "ok"


def window_target(name, args):
    import psutil
    import win32gui

    from .permissions import sensitive
    from .tools import windows

    target = (
        args["application"]
        if name in {"inspecter_interface", "observer_image", "saisir", "raccourci"}
        else args["nom"]
    )
    h = windows.find_window(target)
    pid = windows.apps.window_pid(h)
    title = win32gui.GetWindowText(h)
    if sensitive(title):
        raise PermissionError("Titre sensible.")
    return dict(hwnd=h, pid=pid, titre=title, creation=psutil.Process(pid).create_time())
