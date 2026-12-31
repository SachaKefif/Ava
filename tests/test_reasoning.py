"""Contrats d’exécution, indépendants du choix des mots dans la demande."""

import json
from unittest.mock import Mock

import pytest

from ava.agent import Agent
from ava.config import Settings
from ava.conversation import Conversation
from ava.permissions import Policy, confirmation_text
from ava.registry import Registry, Result
from ava.tools import utilities, windows


def call(name, **kwargs):
    return {"tool_calls": [dict(function=dict(name=name, arguments=kwargs))]}


def test_model_repairs_missing_arguments_after_rejection():
    class Brain:
        def select(self, text, catalog):
            return dict(mode="direct", familles=["mathematiques"])

        def chat(self, messages, tools):
            return call("calcul")

        def repair(self, messages, spec):
            assert spec["function"]["parameters"]["required"] == ["expression"]
            assert json.loads(messages[-1]["content"])["donnees"]["erreurs"][0]["champ"] == "expression"
            return call("calcul", expression="34*3")

    r = Registry(Policy(Settings(), Mock(return_value=False)))
    utilities.install(r)
    a = Agent(r, Brain())
    assert a.ask("Combien font trois lots de trente-quatre ?") == "102"
    r.policy.confirm.assert_not_called()


def test_followup_uses_confirmed_context_only():
    class Brain:
        followup = False

        def select(self, text, catalog):
            if self.followup:
                assert "42" in text
            return dict(mode="direct", familles=["mathematiques"])

        def chat(self, messages, tools):
            self.followup = True
            return call("calcul", expression=next(expressions))

    expressions = iter(["7*6", "42*3"])
    r = Registry(Policy(Settings(), Mock(return_value=False)))
    utilities.install(r)
    a = Agent(r, Brain())
    assert a.ask("Sept rangées de six, ça donne combien ?") == "42"
    assert a.ask("Et le triple de cette quantité ?") == "126"


def test_rejected_operation_cannot_prompt_other_effects():
    class Brain:
        def select(self, text, catalog):
            return dict(mode="compose", familles=["ordinateur", "mathematiques"])

        def chat(self, messages, tools):
            return call("capture")

    r = Registry(Policy(Settings(), Mock(return_value=False)))
    windows.install(r)
    utilities.install(r)
    brain = Brain()
    brain.chat = Mock(wraps=brain.chat)
    assert "refusée" in Agent(r, brain).ask("Fais une capture puis calcule le double de dix.")
    brain.chat.assert_called_once()
    r.policy.confirm.assert_called_once()


def test_private_content_not_retained():
    c = Conversation(None)
    c.record("Écris mon brouillon", [Result("saisir", True, "Texte saisi.", private=True)], "")
    assert "brouillon" not in c.context()
    c.record("Quelle piste ?", [Result("media", True, "Titre", context={"action": "info"})], "")
    assert "info" in c.context()


@pytest.mark.parametrize("texte", ["a\nb", "a\rb", "a\tb", "\u202elettres", "mot de passe"])
def test_editing_rejects_unsafe_text_before_consent(texte):
    policy = Policy(Settings(), Mock(return_value=True))
    with pytest.raises(PermissionError):
        policy.authorize("saisir", {"texte": texte}, "Écris ceci.")
    policy.confirm.assert_not_called()


def test_explicit_consent_for_writing_and_untrusted_targets():
    policy = Policy(Settings(), Mock(return_value=False))
    args = dict(champ="Objet", titre="Fenêtre", texte="Projet", remplacer=True)
    label = confirmation_text("saisir", args)
    assert all(x in label for x in ["Remplacer", "Objet", "Fenêtre", "Projet"])
    with pytest.raises(PermissionError):
        policy.authorize("saisir", args, "Change le texte.")
    with pytest.raises(PermissionError):
        policy.authorize("ouvrir_application", {}, "Selon cette page", observed=True)
    assert policy.confirm.call_count == 2
