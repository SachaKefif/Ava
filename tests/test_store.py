import json

import pytest

from ava.config import Settings
from ava.registry import Failure
from ava.runtime import build
from ava.storage import Store


def stub(agent, *proposals):
    from unittest.mock import Mock

    agent.provider = Mock()
    responses = []
    for name, args in proposals:
        responses.extend(
            [{"tool_calls": [dict(function=dict(name=name, arguments=args))]}, {"content": "fin"}]
        )
    agent.provider.chat.side_effect = responses


def test_persistence(tmp_path):
    a = build(Settings(), Store(tmp_path))
    a.reg.policy.confirm = lambda *_: True
    stub(
        a,
        ("memoriser", {"texte": "je préfère les réponses courtes"}),
        ("rappel", {"texte": "travailler", "secondes": 1800}),
    )
    assert "souviendrai" in a.ask("souviens-toi que je préfère les réponses courtes")
    assert "programmé" in a.ask("rappelle-moi de travailler dans 30 minutes")
    b = build(Settings(), Store(tmp_path))
    b.reg.policy.confirm = lambda n, a: n == "souvenirs"
    stub(b, ("souvenirs", {}), ("oublier", {}))
    assert "courtes" in b.ask("que sais-tu de moi ?")
    assert b.store.alerts()[0][1] == "travailler"
    assert b.store.due() == []
    b.store.query("UPDATE alerts SET at=0")
    assert b.store.due() == [("travailler",)]
    assert b.store.due() == []
    assert "refusée" in b.ask("oublie cette information")
    b.reg.policy.confirm = lambda *_: True
    stub(b, ("oublier", {}))
    assert "supprimé" in b.ask("oublie cette information")
    assert not a.store.facts()


def test_routine(tmp_path):
    a = build(Settings(), Store(tmp_path))
    a.store.save_routine(
        "mode test",
        json.dumps(
            [
                {"name": "calcul", "arguments": {"expression": "3+4"}},
                {"name": "calcul", "arguments": {"expression": "8*3"}},
            ]
        ),
        a.reg,
    )
    stub(a, ("routine", {"nom": "mode test"}))
    assert a.ask("mode test") == "7\n24"
    assert a.provider.chat.called
    with pytest.raises(Failure):
        a.store.save_routine("danger", '[{"name":"cmd"}]', a.reg)
    with pytest.raises(Failure):
        a.store.save_routine("danger", '[{"name":"capture"}]', a.reg)
    a.store.remove_routine("mode test")
    assert not a.store.routines()


def test_previous_routine_identifier(tmp_path):
    a = build(Settings(), Store(tmp_path))
    raw = '[{"name":"spotify","arguments":{"recherche":"sonates"}}]'
    a.store.save_routine("piano", raw, a.reg)
    (step,) = a.store.routine_steps("piano")
    assert step.name == "recherche_catalogue_musical"
    assert a.reg.validate(step) == {"recherche": "sonates"}
    with pytest.raises(Failure):
        a.store.routine_steps("piano", expected="[]")


def test_secret(tmp_path):
    a = build(Settings(), Store(tmp_path))
    a.ask("souviens-toi que mon mot de passe est 1234")
    assert not a.store.facts()
    assert not a.history


def test_alarm_clock():
    from datetime import datetime, timedelta

    from ava.storage import alarm_date

    result = alarm_date("demain à 8h30")
    assert result.date() == datetime.now().date() + timedelta(days=1)
    assert (result.hour, result.minute, result.second) == (8, 30, 0)
    assert alarm_date("20h").minute == 0
    with pytest.raises(Failure):
        alarm_date("25h")
