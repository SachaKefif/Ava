import os
import re
import stat
from datetime import datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import quote_plus, urlsplit

from pydantic import Field

from ..permissions import normal
from ..registry import Failure, Text

DOCUMENTS = set(
    ".pdf .txt .md .docx .xlsx .pptx .odt .ods .odp .png .jpg .jpeg .bmp .gif .webp .mp3 .wav .mp4 .mkv .flac .csv".split()
)


def website(value):
    if "://" not in value:
        value = "https://" + value
    url = urlsplit(value)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username is not None
        or re.search(r'[\s\\<>"\x00-\x1f]', value)
        or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", url.hostname)
    ):
        raise Failure("Adresse web invalide.")
    return value


def install(reg):
    policy = reg.policy

    @reg.tool()
    def web(adresse: Text):
        """Ouvrir une URL HTTP(S) ou un favori dans le navigateur par défaut."""
        url = website(policy.cfg.bookmarks.get(normal(adresse), adresse))
        os.startfile(url)
        return "Ouverture demandée pour " + urlsplit(url).hostname + "."

    @reg.tool()
    def recherche_web(termes: Text):
        """Ouvrir une recherche Internet."""
        os.startfile("https://duckduckgo.com/?q=" + quote_plus(termes))
        return "Recherche transmise au navigateur."

    @reg.tool(private=True)
    def chercher_fichiers(
        nom: str = "",
        extension: str = "",
        dossier: str = "",
        limite: Annotated[int, Field(ge=1, le=30)] = 5,
        depuis: str = "",
        taille_min: Annotated[int, Field(ge=0)] = 0,
    ):
        """Chercher par nom, extension, date minimale AAAA-MM-JJ ou taille en octets, plus récents en premier."""
        roots = (
            [policy.path(dossier)]
            if dossier
            else [policy.path(r) for r in policy.cfg.roots if Path(r).is_dir()]
        )
        hits = {}
        after = datetime.fromisoformat(depuis).timestamp() if depuis else 0
        for base in roots:
            for parent, dirs, names in os.walk(base):
                reg.checkpoint()

                def allowed(d, parent=parent):
                    try:
                        return (
                            not d.startswith(".")
                            and not os.lstat(os.path.join(parent, d)).st_file_attributes
                            & stat.FILE_ATTRIBUTE_REPARSE_POINT
                        )
                    except OSError:
                        return False

                dirs[:] = [d for d in dirs if allowed(d)]
                for n in names:
                    if normal(nom) not in normal(n) or (
                        extension and Path(n).suffix.lower() != "." + extension.lower().lstrip(".")
                    ):
                        continue
                    p = Path(parent) / n
                    try:
                        s = p.lstat()
                        if (
                            not s.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                            and s.st_mtime >= after
                            and s.st_size >= taille_min
                        ):
                            hits[p] = s.st_mtime
                    except OSError:
                        continue
        if not hits:
            raise Failure("Aucun fichier correspondant dans les dossiers autorisés.")
        return "\n".join(str(p) for p in sorted(hits, key=hits.get, reverse=True)[:limite])

    @reg.tool(private=True)
    def lister(dossier: str = ""):
        """Lister un chemin absolu ou les dossiers autorisés."""
        if not dossier:
            return "\n".join(policy.cfg.roots) or "Aucun dossier autorisé."
        return "\n".join(x.name for x in list(policy.path(dossier).iterdir())[:100]) or "Dossier vide."

    @reg.tool(private=True)
    def ouvrir_fichier(chemin: Text):
        """Ouvrir un document, média ou dossier autorisé, par chemin absolu ou @premier après chercher_fichiers pendant cette demande."""
        path = policy.path(chemin)
        if not path.is_dir() and not (path.is_file() and path.suffix.lower() in DOCUMENTS):
            raise Failure("Fichier absent ou type non autorisé.")
        os.startfile(str(path))
        return "Ouverture transmise à Windows."

    @reg.tool()
    def creer_dossier(chemin: Text):
        """Créer un sous-dossier. Chemin absolu ou @racineN/nom selon la demande."""
        folder = policy.path(chemin)
        reg.checkpoint()
        folder.mkdir()
        if not folder.is_dir():
            raise Failure("Création non confirmée.")
        return "Dossier créé."

    @reg.tool()
    def deplacer(source: Text, destination: Text):
        """Déplacer ou renommer un document ou dossier vide sans écrasement sur le même disque. Chemins absolus ou @racineN/nom."""
        a, b = policy.path(source), policy.path(destination)
        if (
            not (
                (a.is_file() and a.suffix.lower() in DOCUMENTS and a.suffix.lower() == b.suffix.lower())
                or (a.is_dir() and not any(a.iterdir()) and str(a) not in policy.cfg.roots)
            )
            or b.exists()
        ):
            raise Failure("Déplacement refusé : vérifiez le type et la destination.")
        reg.checkpoint()
        a.rename(b)
        if a.exists() or not b.exists():
            raise Failure("Déplacement non confirmé.")
        return "Déplacement vérifié."
