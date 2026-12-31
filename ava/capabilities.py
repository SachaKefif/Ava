"""Hierarchical discovery. Metadata describes implementations, never user utterances."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Capability:
    family: str
    requires: str
    effect: str
    limit: str
    risk: str
    remote: bool = False

    @property
    def observes(self):
        return self.risk in {"lecture", "lecture privée"}


def group(family, requires, limit, items):
    for name, effect, risk in items:
        yield name, Capability(family, requires, effect, limit, risk)


CATALOG = dict(
    [
        *group(
            "interface",
            "fenêtre visible non protégée",
            "UI Automation, 20 éléments par vue, références locales temporaires",
            [
                ("observer_bureau", "fenêtres visibles, nom de la fenêtre active", "lecture privée"),
                ("inspecter_interface", "boutons et états internes à une fenêtre", "lecture privée"),
                ("agir_controle", "interaction par référence puis relecture", "interaction"),
            ],
        ),
        *group(
            "applications",
            "session Windows",
            "pas de ligne de commande",
            [
                ("applications", "inventaire ouvert ou installé", "lecture"),
                ("ouvrir_application", "lancer un programme ou un jeu installé", "local"),
                (
                    "fenetre",
                    "fenêtres Windows : activer, réduire, minimiser ou agrandir une fenêtre",
                    "local",
                ),
                ("fermer", "fermeture de programme ou de jeu", "sensible"),
            ],
        ),
        *group(
            "ordinateur",
            "matériel disponible",
            "prise en charge par le pilote",
            [
                ("systeme", "date, heure, batterie, mémoire RAM, CPU, GPU et disques", "lecture"),
                ("alimentation", "alimentation ou verrouillage", "sensible"),
                ("capture", "image de l’écran sur disque", "sensible"),
                ("presse_papiers", "lecture ou copie de texte", "sensible"),
            ],
        ),
        *group(
            "multimedia",
            "périphérique ou lecteur disponible",
            "session active uniquement pour media",
            [
                (
                    "media",
                    "lecture musicale dans tout lecteur (dont Spotify), retour au titre précédent, changement de piste, pause, reprise et identification du morceau",
                    "local",
                ),
                ("volume", "volume sonore en pourcentage ou sourdine", "local"),
                ("luminosite", "luminosité écran", "local"),
            ],
        ),
        *group(
            "fichiers",
            "dossier autorisé",
            "chemin absolu, aucun écrasement",
            [
                ("creer_dossier", "création de répertoire", "local"),
                ("deplacer", "déplacement ou renommage", "sensible"),
                ("lister", "contenu du dossier", "lecture privée"),
                ("chercher_fichiers", "recherche de fichiers", "lecture privée"),
                ("ouvrir_fichier", "ouverture par Windows", "sensible"),
            ],
        ),
        *group(
            "navigateur",
            "fenêtre de navigateur visible",
            "contrôles accessibles uniquement",
            [
                ("onglets", "liste des onglets ouverts", "lecture privée"),
                ("onglet", "sélection ou fermeture d’un onglet par titre", "sensible"),
                ("page_web", "lecture de la page web active et de ses liens", "lecture privée"),
                ("suivre_lien", "navigation par un lien de la page", "externe"),
            ],
        ),
        *group(
            "internet",
            "navigateur par défaut",
            "affichage seulement",
            [
                ("web", "ouverture URL ou favori", "externe"),
                ("recherche_web", "recherche web", "externe"),
                ("spotify", "recherche musicale par titre ou artiste, sans contrôle de lecture", "externe"),
            ],
        ),
        *group(
            "organisation",
            "stockage local",
            "alertes pendant le fonctionnement d’Ava",
            [
                ("memoriser", "mémorisation", "sensible"),
                ("souvenirs", "lecture des souvenirs", "lecture privée"),
                ("oublier", "suppression de souvenir", "sensible"),
                ("rappel", "programmation d’un minuteur, rappel ou alarme", "local"),
                ("rappels", "liste des rappels", "lecture privée"),
                ("annuler_rappel", "retrait de rappel", "sensible"),
            ],
        ),
        *group(
            "mathematiques",
            "nombres finis",
            "unités prises en charge",
            [
                ("calcul", "résultat arithmétique", "lecture"),
                ("convertir", "conversion d’unités", "lecture"),
            ],
        ),
    ]
)


class Discovery:
    def __init__(self, reg):
        self.groups = {}
        for name, tool in reg.tools.items():
            if name != "clarifier":
                self.groups.setdefault(tool.meta.family, {})[name] = tool
                # Windows exposes both display and sound settings as hardware controls.
                if name in {"luminosite", "volume"}:
                    self.groups.setdefault("ordinateur", {})[name] = tool

    def index(self):
        return {key: ", ".join(t.meta.effect for t in items.values()) for key, items in self.groups.items()}

    def select(self, families):
        tools = {}
        for family in families:
            tools.update(self.groups.get(family, {}))
        return tools


def discovery_spec(index):
    return {
        "type": "function",
        "function": {
            "name": "decouvrir",
            "description": "Charger une autre famille d’outils nécessaire à la prochaine étape.",
            "parameters": {
                "type": "object",
                "properties": {"famille": {"type": "string", "enum": list(index)}},
                "required": ["famille"],
            },
        },
    }
