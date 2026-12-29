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
    protected = {
        "inspecter_interface",
        "agir_controle",
        "fermer",
        "alimentation",
        "deplacer",
        "capture",
        "presse_papiers",
        "oublier",
        "creer_dossier",
        "ouvrir_fichier",
        "annuler_rappel",
    }
    explicit = {
        "capture": r"capture|photo de l'ecran",
        "presse_papiers": r"presse[ -]?papiers?|copie",
        "memoriser": r"souviens|retiens|memorise|garde en memoire|note que",
        "oublier": r"oublie|efface|supprime",
    }

    def __init__(self, cfg, confirm):
        self.cfg, self.confirm = cfg, confirm

    def authorize(self, name, args, request, routine=False, observed=False):
        if name in self.explicit and not re.search(self.explicit[name], normal(request)):
            raise PermissionError("Demande explicite nécessaire.")
        if name in {"memoriser", "rappel", "presse_papiers"} and sensitive(str(args)):
            raise PermissionError("Données potentiellement sensibles.")
        network = {"web": "adresse", "spotify": "recherche", "recherche_web": "termes"}
        external = (
            name in network
            and not routine
            and normal(args[network[name]]).removeprefix("https://").removeprefix("http://").rstrip("/")
            not in normal(request)
        )
        if (
            name in self.protected
            or (
                observed
                and name not in {"systeme", "calcul", "convertir", "applications", "clarifier"}
                and not (name in {"volume", "luminosite"} and args.get("action") == "get")
            )
            or external
            or (name == "memoriser" and normal(args["texte"]) not in normal(request))
        ):
            if not self.confirm(name, args):
                raise PermissionError("Action refusée.")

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
