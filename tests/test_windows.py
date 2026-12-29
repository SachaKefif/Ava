import threading

import pytest

from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Failure, Registry
from ava.tools import files, media, utilities, windows


def test_fs(tmp_path):
    r = Registry(Policy(Settings(roots=[str(tmp_path)]), lambda *_: True))
    files.install(r)
    a = tmp_path / "CV.txt"
    a.write_text("test")

    def run(name, **args):
        return r.execute(Call(name=name, arguments=args), "test", threading.Event())

    assert run("chercher_fichiers", nom="CV", extension="txt").text == str(a)
    assert run("creer_dossier", chemin=str(tmp_path / "work")).ok
    dest = tmp_path / "work" / "CV2.txt"
    assert run("deplacer", source=str(a), destination=str(dest)).ok
    a.write_text("new")
    assert not run("deplacer", source=str(a), destination=str(dest)).ok
    assert a.read_text() == "new"
    assert not run("deplacer", source=str(a), destination=str(tmp_path / "x.exe")).ok


def test_calc():
    assert utilities.calculate("2^3 + (3*7)") == 29
    for expr in ("__import__('os')", "9**9999999", "open(1)", "[].x"):
        with pytest.raises(Failure):
            utilities.calculate(expr)


def test_web():
    for url in (
        "file:///abc",
        "javascript:alert(1)",
        "http://x@evil.com",
        "data:text/plain",
        "example.com\\x",
    ):
        with pytest.raises(Failure):
            files.website(url)
    assert files.website("fifa.fr") == "https://fifa.fr"


def test_multistep_schema():

    reg = Registry(Policy(Settings(), lambda *_: False))
    for module in (windows, media, files):
        module.install(reg)
    calls = [
        Call(name="ouvrir_application", arguments={"nom": "spotify"}),
        Call(name="volume", arguments={"action": "set", "valeur": 30}),
        Call(name="ouvrir_application", arguments={"nom": "visual studio code"}),
    ]
    assert len(calls) == 3
    assert [reg.validate(c) for c in calls] == [
        dict(nom="spotify"),
        dict(action="set", valeur=30),
        dict(nom="visual studio code"),
    ]
