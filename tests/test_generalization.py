from threading import Event
from time import monotonic
from unittest.mock import Mock

import pytest

from ava.agent import Agent
from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Registry, Result
from ava.tools import accessibility, utilities, windows
from ava.tools.apps import App
from scripts.evaluate_agent import correct_number


def proposal(name, **args):
    return {"role": "assistant", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def make(*messages, approve=False):
    policy = Policy(Settings(roots=[]), Mock(return_value=approve))
    registry = Registry(policy)
    for module in (windows, utilities, accessibility):
        module.install(registry)
    provider = Mock()
    provider.chat.side_effect = [*messages, {"content": "terminé"}]
    return Agent(registry, provider)


def test_discovery_uses_catalog_and_requires_approval_after_observation(monkeypatch):
    agent = make(
        proposal("applications", installees=True, filtre="plume"),
        proposal("ouvrir_application", nom="Plume Locale"),
    )
    start = Mock()
    monkeypatch.setattr("ava.tools.apps.launch", start)
    monkeypatch.setattr(
        "ava.tools.apps.catalog", lambda **kw: {"plume locale": App("Plume Locale", "SomeId")}
    )
    assert "refusée" in agent.ask("Je voudrais retrouver puis démarrer mon éditeur de prose")
    follow = agent.provider.chat.call_args_list[1].args[0]
    assert "Plume Locale" in follow[-1]["content"] and "SomeId" not in str(follow)
    agent.reg.policy.confirm.assert_called_once()
    start.assert_not_called()


def test_argument_feedback_guides_repair():
    agent = make(proposal("systeme", info="horloge"), proposal("systeme", info="heure"))
    assert " à " in agent.ask("Pourrais-je consulter l’horloge de cet appareil ?")
    obs = agent.provider.chat.call_args_list[1].args[0][-1]["content"]
    assert "enum" in obs and "heure" in obs and "invalid" in obs


def test_unknown_tool_then_recover():
    agent = make(proposal("inconnu"), proposal("calcul", expression="3*5"))
    assert "15" in agent.ask("Le triple de cinq")
    assert "unknown" in agent.provider.chat.call_args_list[1].args[0][-1]["content"]


def test_free_form_question_not_matching_a_prefix():
    agent = make({"content": "Un octet contient huit bits."})
    agent.provider.is_advice.return_value = True
    assert "huit" in agent.ask("Un octet, ça représente combien de bits ?")


def test_clarify_and_resume():
    agent = make(
        proposal("clarifier", question="Combien de parts souhaitez-vous ?"),
        proposal("calcul", expression="80/4"),
    )
    assert agent.ask("Répartis les 80 billes").endswith("?")
    assert agent.ask("quatre parts") == "20.0"
    prompt = agent.provider.chat.call_args_list[1].args[0][-1]["content"]
    assert "80 billes" in prompt and "quatre parts" in prompt


def test_cancelled_context_is_not_reused():
    agent = make(proposal("clarifier", question="Quelle fenêtre ?"))
    agent.ask("Agrandis-la")
    agent.ask("Annule")
    assert agent.provider.chat.call_count >= 2
    assert not agent.pending


def target(expiry=120):
    return accessibility.Target(
        55, 888, 1, "Fixture.exe", "Test", (1, 2), "bouton", "Continuer", ("activer",), monotonic() + expiry
    )


@pytest.mark.parametrize("scope", [{}, {"controls": {"12345678": target(-1)}}])
def test_control_reference_cannot_be_forged_or_replayed(scope):
    agent = make(approve=True)
    call = Call(name="agir_controle", arguments={"reference": "12345678", "action": "activer"})
    r = agent.reg.execute(call, "test", Event(), scope=scope)
    assert not r.ok
    agent.reg.policy.confirm.assert_not_called()


def test_confirmation_contains_real_control_and_target():
    agent = make()
    call = Call(name="agir_controle", arguments={"reference": "12345678", "action": "activer"})
    r = agent.reg.execute(call, "test", Event(), scope={"controls": {"12345678": target()}})
    assert r.code == "denied"
    preview = agent.reg.policy.confirm.call_args.args[1]
    assert preview["controle"] == "Continuer" and preview["application"] == "Fixture.exe"


def test_private_search_only_observes_count():
    data = Result("chercher_fichiers", True, "privé.pdf\nsecond.pdf", private=True).observation()
    assert "privé" not in data and "2" in data and "@premier" in data


def test_numeric_evaluation_does_not_use_substrings():
    assert not correct_number("1234", "23")
    assert correct_number("1,2 kg", "1.2")
