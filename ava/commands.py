import re

from .intents import ALIASES, call, clean, common, complex_clause, launch, negated


def single(text):
    t = clean(text)
    if not t.startswith(("souviens", "retiens", "memorise", "rappelle")) and (
        negated(t) or complex_clause(t)
    ):
        return
    action = common(t)
    if action:
        return action
    m = re.fullmatch(
        r"(?:mets? |lance |demarre )?(?:un )?minuteur(?: de| pour)? (\d+) (secondes?|minutes?|heures?)",
        t,
    )
    if m:
        return call(
            "rappel", texte="Fin du minuteur", secondes=int(m[1]) * {"s": 1, "m": 60, "h": 3600}[m[2][0]]
        )
    m = re.fullmatch(r"(?:mets? |programme )?(?:une |un )?(?:alarme|reveil) (?:a |pour )?(.+)", t)
    if m:
        return call("rappel", texte="Alarme", date=m[1])
    m = re.fullmatch(r"(?:calcule|combien font|combien fait) ([\d.,+*/^() %\-]+)", t)
    if m:
        return call("calcul", expression=m[1])
    if t in ("liste mes rappels", "mes rappels", "quels sont mes rappels"):
        return call("rappels")
    m = re.fullmatch(r"(?:cherche |recherche )(.+?) sur spotify", t)
    if m:
        return call("spotify", recherche=m[1])
    m = re.fullmatch(r"(?:cherche |recherche )(.+?) sur (?:internet|le web)", t)
    if m:
        return call("recherche_web", termes=m[1])
    m = re.fullmatch(
        r"(?:(?:quel est|quelle est|donne|montre) (?:mon|ma|le|la) )?(gpu|cpu|ram|carte graphique|processeur)",
        t,
    )
    if m:
        return call("systeme", info={"carte graphique": "gpu", "processeur": "cpu"}.get(m[1], m[1]))
    if re.fullmatch(r"(?:trouve|cherche|recherche)(?:-moi| moi)? (?:mon |le )?(?:dernier )?cv", t):
        return call("chercher_fichiers", nom="cv", limite=1 if "dernier" in t else 5)
    if t in (
        "que sais-tu de moi",
        "que sais tu de moi",
        "que sais-tu sur moi",
        "de quoi te souviens-tu",
        "comment je m'appelle",
        "quel est mon nom",
    ):
        return call("souvenirs")
    if t in ("oublie ca", "oublie cette information", "oublie cette info"):
        return call("oublier")
    m = re.fullmatch(r"(?:souviens[- ]toi que|retiens que|memorise que) (.+)", t)
    if m:
        return call("memoriser", texte=text.strip()[m.start(1) :].strip(" ."))
    m = re.fullmatch(
        r"rappelle[- ]moi de (.+?) dans (\d+) (secondes?|minutes?|heures?)",
        t,
    )
    if m:
        return call(
            "rappel",
            texte=text.strip()[m.start(1) : m.end(1)],
            secondes=int(m[2]) * {"s": 1, "m": 60, "h": 3600}[m[3][0]],
        )


def direct(text):
    """Produce a complete validated candidate plan, or defer the entire request."""
    original = re.sub(r"(?i)^ok(?:ay|ey)?[\s,]*ava\b[\s,.:!-]*", "", text.strip())
    t = clean(original)
    t = re.sub(r"^(ouvres?|lances?|mets?), +", r"\1 ", t)
    if not t:
        return []
    if t in ("ouvre mon dernier cv", "trouve mon dernier cv et ouvre-le", "trouve et ouvre mon dernier cv"):
        return [call("chercher_fichiers", nom="cv", limite=1), call("ouvrir_fichier", chemin="@premier")]
    if t.startswith(
        (
            "souviens",
            "retiens",
            "memorise",
            "rappelle",
            "calcule",
            "cherche ",
            "recherche ",
        )
    ):
        c = single(original)
        return [c] if c else []
    if negated(t):
        return []
    calls = []
    for part in re.split(r"\s*,?\s+(?:et puis|et(?! un\b)|puis|ensuite)\s+|,\s+(?!et |puis )", t):
        c = single(part)
        if not c and calls and calls[-1].name in ("ouvrir_application", "web"):
            implied = launch("ouvre " + clean(part))
            if implied and (implied.name == "web" or implied.arguments.get("nom") in ALIASES):
                c = implied
        if not c:
            return []
        calls.append(c)
    return calls
