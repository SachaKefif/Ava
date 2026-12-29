"""French command grammar. Match complete clauses and resolve typed slots only."""

import re

from .permissions import normal
from .registry import Call


def call(name, **args):
    return Call(name=name, arguments=args)


# Keep ASR variants inside the app-name slot. Never fuzzy-match arbitrary executables.
GROUPS = {
    "spotify": (
        "spotify music",
        "spot ify",
        "spoti fy",
        "spoti fi",
        "spotifi",
        "spotifaille",
        "spot i fy",
        "spotyfy",
        "spotty fi",
        "spotty five",
        "spotty fly",
        "spottyfy",
        "spoty fi",
        "spoti faille",
    ),
    "calculatrice": (
        "calculette",
        "calculatrice windows",
        "calculatrice de windows",
        "calc",
    ),
    "visual studio code": ("vs code", "vscode", "v s code", "visual studio coat", "visual studio cod"),
    "explorateur de fichiers": (
        "explorer",
        "explorateur",
        "explorateur windows",
    ),
    "opera": ("navigateur opera",),
    "discord": ("dis cord",),
}
ALIASES = {v: k for k, variants in GROUPS.items() for v in (k, *variants)}


def app_name(raw):
    name = normal(raw)
    return ALIASES.get(name, name)


_PREFIX = re.compile(
    r"^(?:(?:ok(?:ay|ey)?[ ,]*)?ava|bonjour ava|salut ava|s'il (?:te|vous) plait|stp|svp|"
    r"(?:est[- ]ce que )?(?:(?:tu|vous) (?:peux|pouvez|pourrais|pourriez)|(?:peux|pourrais)[- ]tu|(?:pouvez|pourriez)[- ]vous)(?: me)?|"
    r"(?:je voudrais|j'aimerais|je veux)(?: que tu)?)[ ,:!?.-]+"
)
_SUFFIX = re.compile(r"[ ,]+(?:s'il (?:te|vous) plait|stp|svp|merci|ava|maintenant)$")
_NEGATIVE = re.compile(r"\b(?:ne|jamais|sans|pas|annule)\b|\bn'")
_COMPLEX = re.compile(r"\b(?:si|sauf|lorsque|quand|apres avoir|puis|ensuite|alors|et)\b")


def clean(text):
    t = normal(text).replace("‑", "-").replace("–", "-").replace("‐", "-")
    t = re.sub(r"^m'es ", "mets ", t)
    t = re.sub(r"\s*'\s*", "'", t)
    while True:
        u = _SUFFIX.sub("", _PREFIX.sub("", t)).strip(" .!?,;:")
        if u == t:
            return u
        t = u


def negated(t):
    return bool(_NEGATIVE.search(t))


def clock(t):
    t = t.replace("-", " ")
    t = re.sub(r"^quelle? aurait il$", "quelle heure est il", t)
    t = re.sub(
        r"^(?:donne|donner|dis|dire|indique|indiquer|affiche|afficher|montre|montrer)(?: moi)? ",
        "",
        t,
    )
    if re.fullmatch(
        r"(?:(?:il est |on est |c'est )?quel(?:le)? heures?(?: (?:est (?:t )?il|il est))?|(?:tu as |as tu |t'as )?(?:l[' ]|la )?heure(?: actuelle| locale| qu'il est)?|"
        r"date|quelle est (?:la date|l'heure(?: actuelle)?))",
        t,
    ):
        return call("systeme", info="heure")


_TRACK = r"(?:musique|titre|chanson|morceau|piste|son)"


def playback(t):
    match = re.fullmatch(
        rf"(?:(?:passe[rz]?|va|mets?|mettre|reviens?|retourne|joue)(?: a| au)? )?(?:(?:la |le )?{_TRACK} )?(suivante?|precedente?|d'apres|d'avant)",
        t,
    )
    if match:
        word = match[1]
        return call(
            "media",
            action="next" if word.startswith("suivant") or word == "d'apres" else "previous",
        )
    for action, pattern in [
        ("next", rf"zappe(?: ce {_TRACK}| cette {_TRACK})?"),
        (
            "pause",
            r"(?:(?:mets?|mettre) (?:la )?(?:musique |lecture )?(?:en )?)?pause(?: la musique)?",
        ),
        (
            "play",
            r"(?:reprends?|reprendre|relance|remets?)(?: la musique| la lecture)?",
        ),
        (
            "info",
            rf"(?:quel(?:le)? {_TRACK}(?: (?:est en cours|est en train de jouer|passe|joue|ecoute-t-on)(?: en ce moment)?)?)",
        ),
    ]:
        if re.fullmatch(pattern, t):
            return call("media", action=action)


def vocabulary():
    units = "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split()
    numbers = dict(enumerate(units))
    numbers.update({n: "dix " + units[n - 10] for n in (17, 18, 19)})
    for n, word in {
        20: "vingt",
        30: "trente",
        40: "quarante",
        50: "cinquante",
        60: "soixante",
        80: "quatre vingt",
    }.items():
        numbers[n] = word
        for i in range(1, 20 if n in (60, 80) else 10):
            numbers[n + i] = word + " " + numbers[i]
    return {**{s: i for i, s in numbers.items()}, "cent": 100, "quatre vingts": 80}


NUMBERS = vocabulary()
_DIRECTION = {
    "augmente": "up",
    "augmenter": "up",
    "augment": "up",
    "monte": "up",
    "monter": "up",
    "baisse": "down",
    "baisser": "down",
    "diminue": "down",
    "diminuer": "down",
    "reduit": "down",
    "reduis": "down",
}
_LEVEL = re.compile(
    r"(?:(?P<verb>[\w ]+?) )?(?:(?:le|la) )?(?P<what>volume|son|luminosite)(?: (?:(?P<prep>a|de) )?(?P<number>[\w -]+?)(?:\s*(?:%|pour cent))?)?$"
)


def level(t):
    for action, pattern in [
        ("mute", r"coupe le son|mode muet|muet"),
        ("unmute", r"remets le son|reactive le son"),
        ("get", r"quel est le volume|volume actuel|niveau sonore"),
        ("up", r"plus fort"),
        ("down", r"moins fort"),
    ]:
        if re.fullmatch(pattern, t):
            return call("volume", action=action, **({"valeur": 10} if action in ("up", "down") else {}))
    if not re.search(r"\b(?:volume|son|luminosite)\b", t):
        return
    m = _LEVEL.fullmatch(t.replace(" un peu ", " "))
    if not m:
        return
    verb = m["verb"] or ""
    direction = _DIRECTION.get(verb)
    if not direction and verb not in (
        "",
        "mets",
        "met",
        "mettre",
        "regle",
        "regler",
        "change",
    ):
        return
    value = m["number"]
    if value:
        value = value.replace("-", " ").replace(" et ", " ")
        number = int(value) if re.fullmatch(r"\d{1,3}", value) else NUMBERS.get(value)
        if number is None:
            return
        action = direction if m["prep"] == "de" else "set"
    else:
        action = direction
        number = 10
    if action:
        return call(
            "volume" if m["what"] in ("volume", "son") else "luminosite", action=action, valeur=number
        )


_OPEN = re.compile(
    r"(?P<verb>ouvres?|ouvrir|lances?|lancer|demarres?|demarrer|mets?|mettre|mes|mais)(?:[- ]moi)? (?P<target>.+)"
)


def launch(t):
    m = _OPEN.fullmatch(t)
    if not m:
        return
    target = re.sub(r"^(?:l'|la |le |mon |ma )?", "", m["target"])
    target = re.sub(r"^(?:application|appli|app|site(?: web)?) ", "", target)
    target = re.sub(r" (?:app|application)$", "", target)
    name = app_name(target)
    if m["verb"] in ("mes", "mais", "met", "mets", "mettre") and name not in GROUPS:
        return
    if re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}", target):
        return call("web", adresse=target)
    if (
        re.fullmatch(r"[\w .'-]+", target)
        and len(target.split()) <= 6
        and not re.search(
            r"\b(?:minuteur|alarme|reveil|dossier|fichier|site|page|avec|pour|dans|sur|en|du)\b",
            target,
        )
    ):
        return call("ouvrir_application", nom=name)


def common(t):
    for rule in (clock, playback, level, launch):
        result = rule(t)
        if result:
            return result
    if re.fullmatch(
        r"(?:combien|quel(?:le)?|ou|donne|donner|montre) [\w '’-]*\bbatterie\b[\w '’-]*|batterie",
        t,
    ):
        return call("systeme", info="batterie")


def complex_clause(t):
    return bool(_COMPLEX.search(t.replace(" et un ", " ")))
