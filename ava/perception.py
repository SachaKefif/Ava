"""Model-independent UI snapshot projection and optional one-shot visual adapter."""

import json
from typing import Protocol

from .capabilities import Capability
from .permissions import sensitive
from .registry import Evidence, Failure


class Vision(Protocol):
    def describe(self, image) -> list[str]: ...


def install_vision(reg, vision: Vision):
    import win32gui
    from PIL import ImageGrab

    from .tools import accessibility

    @reg.tool(
        private=True,
        meta=Capability(
            "interface",
            "fenêtre active autorisée",
            "description visuelle ponctuelle",
            "pixels sans autorité",
            "lecture privée",
        ),
    )
    def observer_image(application: str):
        """Décrire une fenêtre au premier plan si son accessibilité est insuffisante. Aucune action par coordonnées."""
        h = reg.local.binding["hwnd"]
        ident = accessibility.identity(h)
        if not reg.policy.visible(h) or win32gui.GetForegroundWindow() != h:
            raise Failure("Fenêtre hors périmètre ou masquée.")
        reg.checkpoint()
        with ImageGrab.grab(window=h) as image:
            if accessibility.identity(h) != ident:
                raise Failure("Fenêtre modifiée.")
            lines = [
                s[:100] for s in vision.describe(image)[:12] if isinstance(s, str) and not sensitive(s)
            ]
        return Evidence(" · ".join(lines) or "Aucun élément identifié.", {"description": lines})


def affordances(scope, allowed):
    """Offer concrete operations, never arbitrary coordinates or generated text input."""
    options = {}
    if "controls" not in scope:
        options["saisir"] = ("Édition, écriture de texte et sélection dans les champs d’une fenêtre", {})
        options["applications"] = (
            "Gérer directement une application ou sa fenêtre, y compris lancement, fermeture et taille",
            {},
        )
    if "inspecter_interface" in allowed and "controls" not in scope:
        options["inspecter_interface"] = ("Lire une fenêtre par nom, cible = titre ou application", {})
    if "observer_bureau" in allowed and not scope.get("desktop") and "controls" not in scope:
        options["observer_bureau"] = ("Chercher la fenêtre si son nom est inconnu", {})
    rows = []
    controls = scope.get("controls", {})
    for ref, t in sorted(controls.items(), key=lambda item: item[1].rect):
        row = {"nom": t.label, "type": t.role, "état": t.state, "x": t.rect[0], "y": t.rect[1]}
        rows.append(row)
        if "agir_controle" not in allowed or ref in scope.get("used", set()):
            continue
        if t.role == "champ":
            options["saisir"] = (
                "Écrire ou remplacer du texte dans un champ à l’aide des outils d’édition",
                {},
            )
            row.setdefault("choix", []).append("saisir")
        for action in t.actions:
            if action == "cliquer" and len(t.actions) > 1:
                continue
            if action == "activer" and "basculer" in t.actions:
                continue
            effect = (
                {"coché": "décocher", "décoché": "cocher"}.get(t.state, action)
                if action == "basculer"
                else action
            )
            key = f"{effect}_{len(options)}"
            row.setdefault("choix", []).append(key)
            options[key] = (
                f"{effect} « {t.label} » à x={t.rect[0]}, y={t.rect[1]}",
                dict(reference=ref, action=action),
            )
    if "controls" in scope or scope.get("desktop"):
        options["outils"] = ("Explorer d’autres capacités si nécessaire", {})
    if scope.get("controls") is not None:
        options["terminer"] = ("L’état observé satisfait déjà tout l’objectif", {})
    options["preciser"] = ("Information indispensable impossible à observer, cible = question", {})
    if rows:
        xs = sorted(set(r["x"] for r in rows))
        ys = sorted(set(r["y"] for r in rows))
        for row in rows:
            if len(xs) > 1:
                row["horizontal"] = (
                    "gauche" if row["x"] == xs[0] else "droite" if row["x"] == xs[-1] else "milieu"
                )
            if len(ys) > 1:
                row["vertical"] = "haut" if row["y"] == ys[0] else "bas" if row["y"] == ys[-1] else "milieu"
    payload = json.dumps(
        {
            "vue": rows,
            "déjà réalisé": scope.get("changes", []),
            "fenetres": scope.get("desktop", []),
            "actions": {k: v[0] for k, v in options.items()},
        },
        ensure_ascii=False,
    )
    return options, payload


def ui_message(provider, objective, scope, allowed):
    options, payload = affordances(scope, allowed)
    if "controls" in scope and callable(getattr(type(provider), "effects", None)):
        # Bind the short plan to the actual observed elements. On any unexpected
        # change, discard the remainder and ask the provider against the new view.
        snapshot = {k: (v.label, v.role, v.actions, v.state, v.rect) for k, v in scope["controls"].items()}
        pending = scope.pop("ui_plan", None)
        plan = None
        if pending:
            before, prior, remaining = pending
            if (
                snapshot.keys() == before.keys()
                and all(snapshot[k] == before[k] for k in snapshot if k != prior)
                and snapshot[prior][3] != before[prior][3]
            ):
                plan = remaining or [("terminer", {})]
        if plan is None:
            selection = provider.effects(objective, payload, list(options))
            plan = [(key, options[key][1]) for key in dict.fromkeys(selection)]
        key, args = plan[0]
        if args:
            scope["ui_plan"] = (snapshot, args["reference"], plan[1:])
            return {"tool_calls": [{"function": {"name": "agir_controle", "arguments": args}}]}
        choice = {"operation": key}
    else:
        choice = provider.choose_ui(objective, payload, list(options))
    key = choice["operation"]
    target = choice.get("cible", "")
    if key == "applications":
        return {
            "tool_calls": [dict(function=dict(name="decouvrir", arguments={"famille": "applications"}))]
        }
    if key == "saisir":
        return {"tool_calls": [dict(function=dict(name="decouvrir", arguments={"famille": "edition"}))]}
    if key == "outils":
        return None
    if key == "terminer":
        return {"content": "fin"}
    name = key
    args = options[key][1]
    if args:
        name = "agir_controle"
    elif key == "inspecter_interface":
        args = {"application": target}
    elif key == "preciser":
        name, args = "clarifier", {"question": target}
    return {"tool_calls": [{"function": {"name": name, "arguments": args}}]}
