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

    def __init__(self, cfg, confirm, *, confirm_local=False):
        self.confirm_local = confirm_local
        self.cfg, self.confirm = cfg, confirm

    def visible(self, hwnd):
        return True

    def authorize(self, name, args, request, routine=False, observed=False, risk=None):
        import time

        if not request.strip():
            raise PermissionError("Objectif absent.")
        if name == "saisir" and any(unicodedata.category(c) in {"Cf", "Cc"} for c in args.get("texte", "")):
            raise PermissionError("La saisie doit tenir sur une seule ligne.")
        if name in {"memoriser", "rappel", "presse_papiers", "saisir"} and sensitive(str(args)):
            raise PermissionError("Données potentiellement sensibles.")
        if routine and name in {"capture", "presse_papiers", "memoriser", "oublier"}:
            raise PermissionError("Action directe uniquement.")
        risk = risk or (self.CATALOG[name].risk if name in self.CATALOG else "sensible")
        harmless = risk == "lecture" or (
            name in {"volume", "luminosite", "media"} and args.get("action") in ("get", "info")
        )
        # Explicitly bounded native actions are reversible. Never use UI text
        # or a suggested application from an untrusted window to grant consent.
        if name == "onglet" and args.get("action") == "activer":
            risk = "local"
        if risk == "local" and not self.confirm_local and not observed:
            return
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


def confirmation_text(name, args):
    """Plain text in the existing native dialog. Never render tool JSON or markup."""

    def value(key):
        text = str(args.get(key, ""))
        return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())

    title = value("titre") or value("nom") or value("application")
    if name == "saisir":
        verb = "Remplacer le contenu" if args.get("remplacer") else "Compléter le contenu"
        return f"{verb} de « {value('champ')} » dans {title} avec « {value('texte')} » ?"
    if name == "raccourci":
        return f"Appliquer {value('touches')} au champ « {value('champ')} » dans {title} ?"
    if name == "creer_onglet":
        return "Créer un nouvel onglet dans le navigateur ?"
    if name == "rediger_courriel":
        verb = "Envoyer" if value("action") == "envoyer" else "Enregistrer un brouillon"
        return f"{verb} depuis {value('compte')} pour {value('destinataire')} ?\nObjet · {value('objet')}\n\n{args['texte']}"
    if name == "lire_courriels":
        query = value("recherche") or "derniers messages"
        return f"Lire jusqu’à {value('nombre')} extraits Gmail de {value('compte')} · {query} ?"
    if name == "lire_agenda":
        return f"Lire l’agenda de {value('compte')} du {value('debut')} au {value('fin')} ?"
    if name == "creer_evenement":
        return f"Ajouter « {title} » dans l’agenda de {value('compte')} du {value('debut')} au {value('fin')} ?"
    if name == "alimentation":
        return {
            "verrouiller": "Verrouiller ce PC ?",
            "veille": "Mettre ce PC en veille ?",
            "arreter": "Éteindre ce PC ? Enregistrez votre travail avant de continuer.",
            "redemarrer": "Redémarrer ce PC ? Enregistrez votre travail avant de continuer.",
        }.get(value("action"), "Modifier l’état de ce PC ?")
    if name == "agir_controle":
        verb = {
            "activer": "Activer",
            "basculer": "Basculer",
            "selectionner": "Sélectionner",
            "cliquer": "Cliquer sur",
            "developper": "Développer",
            "replier": "Replier",
            "tout_selectionner": "Sélectionner tout le texte de",
            "debut_texte": "Placer le curseur au début de",
            "fin_texte": "Placer le curseur à la fin de",
        }.get(value("action"), "Envoyer la flèche " + value("action") + " à")
        return f"{verb} « {value('controle') or value('type')} » dans {value('application')} ({value('fenetre')}) ?"
    if name == "presse_papiers":
        return (
            "Remplacer le contenu du presse-papiers ?"
            if value("texte")
            else "Lire le contenu du presse-papiers ?"
        )
    if name in {"media", "volume", "luminosite"}:
        action = value("action")
        if name == "media":
            verb = {
                "next": "Passer au morceau suivant",
                "previous": "Revenir au morceau précédent",
                "pause": "Mettre en pause",
                "play": "Reprendre la lecture",
            }.get(action, "Contrôler la lecture")
            return f"{verb} sur {value('lecteur').split('!')[0].split('_')[0]} ?"
        target = "le volume" if name == "volume" else "la luminosité"
        amount = value("valeur")
        return {
            "set": f"Régler {target} à {amount} % ?",
            "up": f"Augmenter {target} de {amount} points ?",
            "down": f"Baisser {target} de {amount} points ?",
            "mute": "Couper le son ?",
            "unmute": "Rétablir le son ?",
        }.get(action, f"Modifier {target} ?")
    return {
        "onglets": "Lire les titres des onglets visibles ?",
        "onglet": ("Fermer" if value("action") == "fermer" else "Sélectionner")
        + f" l’onglet « {title} » dans {value('navigateur')} ?",
        "page_web": f"Lire le texte visible et les liens de « {title} » ?",
        "suivre_lien": f"Suivre « {title} » depuis {value('site')} vers {value('destination')} ?",
        "fermer": f"Fermer « {title} » ? Vérifiez que votre travail est enregistré.",
        "ouvrir_application": f"Ouvrir {value('application') or title} ?",
        "fenetre": f"{value('action').capitalize()} la fenêtre « {title} » ?",
        "observer_bureau": "Lire les titres des fenêtres ouvertes ?",
        "inspecter_interface": f"Lire les commandes et les libellés de « {title} » ?",
        "observer_image": f"Analyser une image de « {title} » ?",
        "capture": "Enregistrer une capture de l’écran sur ce PC ?",
        "web": f"Ouvrir {value('destination') or value('adresse')} dans le navigateur ?",
        "recherche_web": f"Rechercher « {value('termes')} » sur Internet ?",
        "recherche_catalogue_musical": f"Rechercher « {value('recherche')} » sur Spotify ?",
        "deplacer": f"Déplacer « {value('source')} » vers « {value('destination')} » ?",
        "ouvrir_fichier": f"Ouvrir « {value('chemin')} » ?",
        "creer_dossier": f"Créer le dossier « {value('chemin')} » ?",
        "lister": f"Afficher le contenu de {value('dossier') or 'vos dossiers autorisés'} ?",
        "chercher_fichiers": f"Rechercher « {value('nom') or value('extension') or 'tous les fichiers'} » dans {value('dossier') or 'vos dossiers autorisés'} ?",
        "memoriser": f"Retenir « {value('texte')} » sur ce PC ?",
        "souvenirs": "Afficher vos souvenirs enregistrés ?",
        "oublier": f"Effacer le souvenir « {value('souvenir')} » ?",
        "rappel": f"Programmer le rappel « {value('texte')} » ?",
        "rappels": "Afficher vos prochains rappels ?",
        "annuler_rappel": f"Supprimer le rappel n° {value('identifiant')} ?",
    }.get(name, "Autoriser cette action supplémentaire ?")
