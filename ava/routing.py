"""Choose a route before any action runs. Partial parses never trigger side effects."""

import re
import time
from dataclasses import dataclass

from .commands import direct
from .intents import app_name, clean, negated
from .registry import Call, Cancelled, bounded


@dataclass
class Route:
    mode: str
    calls: list[Call]
    normalized: str


# Empêche la réinterprétation des anciennes commandes par le modèle multilingue.
# Seul le début de la requête est contrôlé pour préserver les noms propres et les titres.
_UNSUPPORTED = re.compile(
    r"^(?:what|when|where|why|which|who|how|tell|give|show|is it|do you|could|can|would|will|please|hey|i |"
    r"open|launch|run|start|fire up|search|close|switch|time|next|previous|last|play|pause music|pause the|"
    r"music|resume(?: music| playback| the music)?$|skip|go to|go back|mute|unmute|increase|raise|turn|lower|decrease|set|adjust|volume up|volume down|"
    r"louder|quieter|battery|brightness|calculate|remember|remind|forget|copy|read|take|don't|dont|do not|never|cancel)\b"
)


def route(text, bookmarks):
    t = clean(text)
    if not t:
        return Route("empty", [], t)
    if _UNSUPPORTED.match(t) and not text.casefold().startswith("résume"):
        return Route("unsupported", [], t)
    if (
        negated(t)
        and re.match(r"^(?:ne |n\x27|jamais |pas |annule(?: la commande| tout)?$)", t)
        and not re.match(r"(souviens|retiens|memorise|rappelle)", t)
    ):
        return Route("negative", [], t)
    candidates = direct(text)
    for call in candidates:
        if call.name == "ouvrir_application" and call.arguments["nom"] in bookmarks:
            call.name = "web"
            call.arguments = {"adresse": call.arguments["nom"]}
    if not candidates:
        return Route("ollama", [], t)
    return Route("direct" if len(candidates) == 1 else "composite", candidates, t)


def native_calls(raw):
    calls = []
    for item in raw:
        f = item["function"]
        c = Call(name=f["name"], arguments=f["arguments"])
        if c.name == "ouvrir_application" and isinstance(c.arguments.get("nom"), str):
            c.arguments["nom"] = app_name(c.arguments["nom"])
        calls.append(c)
    return calls


def plan_composite(text, candidates, registry, provider, cancel, emit):
    """Use a narrow native tool set. If Qwen misses or invents a step, keep the full local plan."""
    names = list(dict.fromkeys(c.name for c in candidates))
    if any(
        n not in registry.tools or registry.tools[n].private or n in registry.policy.protected
        for n in names
    ):
        emit("route", "Plan local privé")
        return candidates
    schemas = [registry.tools[n].spec() for n in names]
    messages = [
        {
            "role": "system",
            "content": "Appelle les outils natifs pour toutes les actions de cette demande, dans l’ordre demandé. Aucun texte. N’ajoute rien.",
        },
        {"role": "user", "content": text},
    ]
    emit("state", "thinking")
    started = time.perf_counter()

    def signature(calls):
        return [(c.name, registry.validate(c)) for c in calls]

    try:
        # A complete, independently parsed plan need not wait for a cold model load.
        msg = bounded(lambda: provider.chat(messages, schemas), min(6, registry.policy.cfg.timeout), cancel)
        emit("metric", ("llm", (time.perf_counter() - started) * 1000))
        proposed = native_calls(msg.get("tool_calls") or [])
        if signature(proposed) == signature(candidates):
            emit("route", "Ollama · plan vérifié")
            return proposed
        emit("route", "Plan Ollama incomplet ou différent · plan local vérifié")
    except Cancelled:
        raise
    except Exception as e:
        emit("route", f"Plan local de secours ({type(e).__name__})")
    return candidates
