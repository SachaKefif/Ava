import json
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from typing import Annotated

from pydantic import Field

from .permissions import normal, sensitive
from .registry import Call, Failure, Text


def alarm_date(value):
    match = re.fullmatch(
        r"(?:(demain|aujourd'hui) (?:a )?)?(\d{1,2})\s*(?:h(?:eures?)?|:)\s*(\d{1,2})?",
        normal(value),
    )
    if match:
        now = datetime.now()
        try:
            dt = now.replace(hour=int(match[2]), minute=int(match[3] or 0), second=0, microsecond=0)
        except ValueError:
            raise Failure("Heure non valide.")
        if match[1] == "demain" or (not match[1] and dt <= now):
            dt += timedelta(days=1)
        return dt
    import dateparser

    return dateparser.parse(
        value, languages=["fr"], settings={"PREFER_DATES_FROM": "future", "DATE_ORDER": "DMY"}
    )


class Store:
    def __init__(self, root):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "ava.sqlite3"
        with closing(self.connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, at REAL);
            CREATE TABLE IF NOT EXISTS routines(name TEXT PRIMARY KEY, steps TEXT);
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=3)

    def query(self, sql, params=()):
        with closing(self.connect()) as db, db:
            return db.execute(sql, params).fetchall()

    def remember(self, text):
        if sensitive(text):
            raise Failure("Contenu sensible refusé.")
        self.query("INSERT OR IGNORE INTO facts(text) VALUES (?)", (text,))

    def facts(self, term=""):
        return [
            (i, s)
            for i, s in self.query("SELECT id,text FROM facts ORDER BY id DESC")
            if normal(term) in normal(s)
        ]

    def forget(self, key):
        return self.query("DELETE FROM facts WHERE id=? RETURNING id", (key,))

    def alerts(self):
        return self.query("SELECT id,text,at FROM alerts ORDER BY at")

    def due(self):
        return self.query("DELETE FROM alerts WHERE at<=? RETURNING text", (time.time(),))

    def routines(self):
        return dict(self.query("SELECT name,steps FROM routines ORDER BY name"))

    @staticmethod
    def routine_call(item):
        step = Call.model_validate(item)
        # Compatibilité des routines enregistrées avec le précédent identifiant technique.
        if step.name == "spotify":
            step.name = "recherche_catalogue_musical"
        return step

    def routine_steps(self, name, *, expected=None):
        rows = self.query("SELECT steps FROM routines WHERE name=?", (name,))
        if not rows:
            raise Failure("Routine introuvable.")
        if expected is not None and rows[0][0] != expected:
            raise Failure("Routine modifiée.")
        steps = [self.routine_call(x) for x in json.loads(rows[0][0])]
        if not 1 <= len(steps) <= 12:
            raise Failure("Routine invalide.")
        return steps

    def save_routine(self, name, raw, reg, old=None):
        name = normal(name)
        data = json.loads(raw)
        if not name or len(name) > 60 or not isinstance(data, list) or not 1 <= len(data) <= 12:
            raise Failure("Nom requis et 1 à 12 étapes.")
        if sensitive(raw) or sensitive(name):
            raise Failure("Données sensibles refusées.")
        for item in data:
            step = self.routine_call(item)
            reg.validate(step)
            if step.name in {"capture", "presse_papiers", "memoriser", "oublier"}:
                raise Failure("Cet outil nécessite une demande directe.")
        with closing(self.connect()) as db, db:
            if old:
                db.execute("DELETE FROM routines WHERE name=?", (old,))
            db.execute("INSERT INTO routines VALUES (?,?)", (name, raw))

    def remove_routine(self, name):
        self.query("DELETE FROM routines WHERE name=?", (name,))

    def install(self, reg):
        @reg.tool(private=True)
        def memoriser(texte: Text):
            """Retenir un fait ou une préférence explicitement demandé."""
            reg.checkpoint()
            self.remember(texte)
            return "Je m’en souviendrai."

        @reg.tool(private=True)
        def souvenirs(recherche: str = ""):
            """Consulter les informations mémorisées, éventuellement par mot clé."""
            return (
                "\n".join(f"{i} · {s}" for i, s in self.facts(recherche)[:35])
                or "Aucun souvenir correspondant."
            )

        def bind_fact(args):
            facts = self.facts()
            if not facts:
                raise Failure("Souvenir introuvable.")
            key = args["identifiant"] or facts[0][0]
            if key not in dict(facts):
                raise Failure("Souvenir introuvable.")
            return {"identifiant": key}, {"identifiant": key, "souvenir": dict(facts)[key]}

        reg.prepare["oublier"] = bind_fact

        @reg.tool(private=True)
        def oublier(identifiant: int = 0):
            """Oublier un souvenir par numéro, ou le dernier pour 0."""
            facts = self.facts()
            reg.checkpoint()
            if not facts or not self.forget(identifiant or facts[0][0]):
                raise Failure("Souvenir introuvable.")
            return "Souvenir supprimé."

        @reg.tool()
        def rappel(texte: Text, secondes: Annotated[int, Field(ge=0, le=31536000)] = 0, date: str = ""):
            """Programmer rappel, alarme ou minuteur. Délai en secondes OU date locale (ex. demain à 8h)."""
            if bool(date) == bool(secondes):
                raise Failure("Précisez une date ou une durée.")
            if date:
                dt = alarm_date(date)
                if not dt or dt.timestamp() <= time.time():
                    raise Failure("Date future non reconnue.")
                due = dt.timestamp()
            else:
                due = time.time() + secondes
            reg.checkpoint()
            self.query("INSERT INTO alerts(text,at) VALUES (?,?)", (texte, due))
            return datetime.fromtimestamp(due).strftime("Rappel programmé le %d/%m à %H h %M min %S s.")

        @reg.tool(private=True)
        def rappels():
            """Lister les rappels et alarmes à venir."""
            return (
                "\n".join(
                    f"{i} · {datetime.fromtimestamp(t):%d/%m %H:%M} · {s}" for i, s, t in self.alerts()
                )
                or "Aucun rappel."
            )

        @reg.tool()
        def annuler_rappel(identifiant: int):
            """Supprimer un rappel par numéro."""
            reg.checkpoint()
            if not self.query("DELETE FROM alerts WHERE id=? RETURNING id", (identifiant,)):
                raise Failure("Rappel absent.")
            return "Rappel supprimé."
