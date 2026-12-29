import re
import unicodedata
from pathlib import Path, PureWindowsPath


def normal(value):
    s = unicodedata.normalize("NFKD", value.casefold().replace("’", "'"))
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split()).strip(" .!?,;")


def sensitive(text):
    return bool(
        re.search(
            r"mot de passe|password|passphrase|secret|cle (?:api|privee)|api[_ -]?key|token|iban|carte bancaire|\bpin\b|(?:\d[ -]?){13,}|[A-Za-z0-9_=-]{32,}",
            normal(text),
        )
    )


class Policy:
    from .capabilities import CATALOG

    protected = {
        n for n, m in CATALOG.items() if m.risk in {"sensible", "externe", "interaction", "lecture privée"}
    }

    def __init__(self, cfg, confirm):
        self.cfg, self.confirm = cfg, confirm

    def visible(self, hwnd):
        return True

    def authorize(self, name, args, request, routine=False, observed=False, risk=None):
        import time

        if not request.strip():
            raise PermissionError("Objectif absent.")
        if name in {"memoriser", "rappel", "presse_papiers"} and sensitive(str(args)):
            raise PermissionError("Données potentiellement sensibles.")
        if routine and name in {"capture", "presse_papiers", "memoriser", "oublier"}:
            raise PermissionError("Action directe uniquement.")
        # Fail closed for extensions. After exposure to untrusted data every effect
        # needs independent, one-operation consent. No voice/model confirmations.
        risk = risk or (self.CATALOG[name].risk if name in self.CATALOG else "sensible")
        harmless = risk == "lecture" or (
            name in {"volume", "luminosite", "media"} and args.get("action") in ("get", "info")
        )
        if not harmless:
            start = time.monotonic()
            preview = {"objectif": request, "risque": risk, **args}
            if not self.confirm(name, preview) or time.monotonic() - start >= 60:
                raise PermissionError("Action refusée ou autorisation expirée.")

    def path(self, raw):
        raw = str(raw).replace("/", "\\")
        win = PureWindowsPath(raw)
        if not win.is_absolute() or raw.startswith("\\") or ":" in raw[2:] or win.is_reserved():
            raise PermissionError("Chemin local absolu requis.")
        if any(
            s == ".." or s.endswith((" ", ".")) or PureWindowsPath(s).is_reserved() for s in win.parts[1:]
        ):
            raise PermissionError("Chemin interdit.")
        p = Path(raw)
        if not any(
            p.is_relative_to(Path(r)) and p.resolve().is_relative_to(Path(r).resolve())
            for r in self.cfg.roots
            if Path(r).is_absolute() and not r.startswith("\\") and Path(r).is_dir()
        ):
            raise PermissionError("Dossier hors des emplacements autorisés.")
        return p.resolve()
