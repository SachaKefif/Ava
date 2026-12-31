"""Small official REST adapters. Nothing is sent outside an authorized tool invocation."""

import base64
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from email.message import EmailMessage
from typing import Annotated, Literal

from pydantic import Field

from ..capabilities import Capability
from ..permissions import sensitive
from ..registry import Evidence, Failure, Text, Unverified
from .oauth import Service

Count = Annotated[int, Field(ge=1, le=5)]
Short = Annotated[str, Field(min_length=1, max_length=120)]
Address = Annotated[
    str,
    Field(max_length=254, pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.[a-zA-Z]{2,63}$"),
]


def remote(family, requires, effect, limit, risk):
    return Capability(family, requires, effect, limit, risk, remote=True)


def clean(value, size=120):
    text = " ".join(str(value).split())
    return "[masqué]" if sensitive(text) else text[:size]


def prepare(service, args):
    if any(
        sensitive(v) or any(unicodedata.category(c) in {"Cf", "Cc"} and c != "\n" for c in v)
        for v in args.values()
        if isinstance(v, str)
    ):
        raise PermissionError("Données sensibles ou caractères invisibles.")
    account = service.account()
    if not account:
        raise PermissionError("Reconnectez le compte Google dans les réglages.")
    return args, dict(args, compte=account)


def gmail(reg):
    reg.prepare["lire_courriels"] = lambda args: prepare(GMAIL, args)

    @reg.tool(
        private=True,
        meta=remote(
            "gmail",
            "Gmail connecté",
            "recherche et lecture d’extraits de mails Gmail",
            "5 messages",
            "lecture privée",
        ),
    )
    def lire_courriels(recherche: Annotated[str, Field(max_length=180)] = "", nombre: Count = 3):
        """Derniers messages et extraits. recherche facultative avec syntaxe Gmail, par exemple is:unread."""
        result = GMAIL.request(reg, "GET", "messages", params={"q": recherche, "maxResults": nombre})
        rows = []
        for item in result.get("messages", [])[:nombre]:
            ident = item["id"]
            if not re.fullmatch("[a-zA-Z0-9_-]+", ident):
                raise Failure("Message introuvable.")
            msg = GMAIL.request(
                reg,
                "GET",
                "messages/" + ident,
                params={"format": "full", "fields": "snippet,payload(headers)"},
            )
            headers = {x["name"].lower(): x["value"] for x in msg.get("payload", {}).get("headers", [])}
            rows.append(
                dict(
                    de=clean(headers.get("from", "")),
                    objet=clean(headers.get("subject", "")),
                    extrait=clean(msg.get("snippet", ""), 280),
                )
            )
        return Evidence(
            "\n".join(f"{r['de']} · {r['objet']}\n{r['extrait']}" for r in rows)
            or "Aucun courriel trouvé.",
            {"messages": rows},
        )

    def envelope(args):
        if "\n" in args["objet"] or not args["texte"].strip():
            raise Failure("Objet invalide.")
        return prepare(GMAIL, args)

    reg.prepare["rediger_courriel"] = envelope

    @reg.tool(
        private=True,
        meta=remote(
            "gmail",
            "Gmail connecté",
            "composer un brouillon Gmail ou envoyer un courriel",
            "un destinataire explicite",
            "externe",
        ),
    )
    def rediger_courriel(
        destinataire: Address,
        objet: Short,
        texte: Text,
        action: Literal["brouillon", "envoyer"] = "brouillon",
    ):
        """Créer un brouillon par défaut. Envoyer seulement sur demande explicite. Ne jamais inventer d’adresse."""
        msg = EmailMessage()
        msg["To"] = destinataire
        msg["Subject"] = objet
        msg.set_content(texte)
        payload = {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}
        draft = action == "brouillon"
        data = GMAIL.request(
            reg,
            "POST",
            "drafts" if draft else "messages/send",
            json={"message": payload} if draft else payload,
        )
        if not data.get("id") or (draft and not data.get("message", {}).get("id")):
            raise Unverified("Réponse Gmail incomplète. Vérifiez le compte.")
        return "Brouillon créé dans Gmail." if draft else "Envoi confirmé par Gmail."


def day(value):
    import dateparser

    try:
        return date.fromisoformat(value)
    except ValueError:
        pass
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise Failure("Date invalide.")
    parsed = dateparser.parse(
        value.replace("’", "'"), languages=["fr"], settings={"PREFER_DATES_FROM": "future"}
    )
    if not parsed:
        raise Failure("Précisez une date.")
    return parsed.date()


def local(d, hour="00:00"):
    moment = datetime.combine(d, time.fromisoformat(hour))
    aware = moment.astimezone()
    if datetime.fromtimestamp(aware.timestamp()) != moment:
        raise Failure("Cette heure locale n’existe pas.")
    return aware


def calendar(reg):
    def interval(args):
        start = day(args["jour"])
        end = start + timedelta(days=args["jours"])
        args, preview = prepare(CALENDAR, dict(args, jour=start.isoformat()))
        preview.update(debut=start.strftime("%d/%m/%Y"), fin=(end - timedelta(days=1)).strftime("%d/%m/%Y"))
        return args, preview

    reg.prepare["lire_agenda"] = interval

    @reg.tool(
        private=True,
        meta=remote(
            "agenda",
            "Google Agenda connecté",
            "consulter les rendez-vous de Google Calendar",
            "agenda principal",
            "lecture privée",
        ),
    )
    def lire_agenda(jour: Short = "aujourd'hui", jours: Annotated[int, Field(ge=1, le=31)] = 1):
        """Lister les 10 premiers événements depuis le jour indiqué inclus. jour en français ou AAAA-MM-JJ, jours = durée."""
        start = date.fromisoformat(jour)
        data = CALENDAR.request(
            reg,
            "GET",
            "events",
            params={
                "timeMin": local(start).isoformat(),
                "timeMax": local(start + timedelta(days=jours)).isoformat(),
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": 10,
                "fields": "items(summary,start,end),nextPageToken",
            },
        )

        def fmt(obj):
            if "dateTime" in obj:
                return datetime.fromisoformat(obj["dateTime"]).astimezone().strftime("%d/%m %H:%M")
            return date.fromisoformat(obj["date"]).strftime("%d/%m")

        rows = [
            dict(titre=clean(e.get("summary", "Occupé")), debut=fmt(e["start"]), fin=fmt(e["end"]))
            for e in data.get("items", [])[:10]
        ]
        lines = [f"{r['debut']} · {r['titre']}" for r in rows]
        if data.get("nextPageToken"):
            lines.append("D’autres événements suivent.")
        return Evidence("\n".join(lines) or "Aucun événement sur cette période.", {"evenements": rows})

    def meeting(args):
        start = local(day(args["jour"]), args["heure"])
        end = (start + timedelta(minutes=args["minutes"])).astimezone()
        args, preview = prepare(CALENDAR, dict(args, jour=start.date().isoformat()))
        preview.update(
            debut=start.strftime("%d/%m/%Y à %H:%M"),
            fin=end.strftime("%d/%m/%Y à %H:%M"),
            start=start.isoformat(),
            end=end.isoformat(),
        )
        return args, preview

    reg.prepare["creer_evenement"] = meeting

    @reg.tool(
        private=True,
        meta=remote(
            "agenda",
            "Google Agenda connecté",
            "créer un rendez-vous Google Calendar",
            "sans invités",
            "externe",
        ),
    )
    def creer_evenement(
        titre: Short,
        jour: Short,
        heure: Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")],
        minutes: Annotated[int, Field(ge=1, le=1440)] = 60,
    ):
        """Ajouter un événement. jour en français ou AAAA-MM-JJ, heure locale HH:MM, durée en minutes."""
        approved = reg.local.approved
        data = CALENDAR.request(
            reg,
            "POST",
            "events",
            json={
                "summary": titre,
                "start": {"dateTime": approved["start"]},
                "end": {"dateTime": approved["end"]},
            },
        )
        if (
            not data.get("id")
            or data.get("summary") != titre
            or data.get("status") != "confirmed"
            or not all(
                data.get(k, {}).get("dateTime")
                and datetime.fromisoformat(data[k]["dateTime"]) == datetime.fromisoformat(approved[k])
                for k in ("start", "end")
            )
        ):
            raise Unverified("Création non confirmée. Vérifiez votre agenda.")
        return f"Événement ajouté le {approved['debut']}."


GMAIL = Service(
    "gmail",
    "Gmail",
    ["gmail.readonly", "gmail.compose"],
    "https://gmail.googleapis.com/gmail/v1/users/me/",
    gmail,
)
CALENDAR = Service(
    "calendar",
    "Google Agenda",
    ["calendar.events.owned"],
    "https://www.googleapis.com/calendar/v3/calendars/primary/",
    calendar,
)
