from pathlib import Path

import pytest

from ava.config import Settings
from ava.permissions import Policy, sensitive


def test_endpoint():
    with pytest.raises(ValueError):
        Settings(endpoint="https://example.com")


def test_files(tmp_path):
    p = Policy(Settings(roots=[str(tmp_path)]), lambda *_: False)
    assert p.path(tmp_path / "ok.txt") == tmp_path / "ok.txt"
    for path in [
        tmp_path / "../no",
        r"\\example.com\x",
        tmp_path / "a.txt:secret",
        tmp_path / "con",
        Path("relative"),
        tmp_path.parent / "outside",
    ]:
        with pytest.raises(PermissionError):
            p.path(path)


def test_permissions():
    p = Policy(Settings(), lambda *_: False)
    for name in p.protected:
        with pytest.raises(PermissionError):
            p.authorize(name, {}, "capture clipboard oublie")
    p.confirm = lambda *_: True
    for name in p.explicit:
        with pytest.raises(PermissionError):
            p.authorize(name, {}, "bonjour")
    assert sensitive("mon mot de passe est xyz")
    assert sensitive("remember my API key")
