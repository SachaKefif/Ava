import base64
import hashlib
import json
import os
import secrets
from datetime import date, timedelta
from email import message_from_bytes, policy
from threading import Event, Thread
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from ava.agent import Agent
from ava.config import Settings
from ava.integrations import google, install, oauth
from ava.permissions import Policy, confirmation_text
from ava.registry import Call, Registry


@pytest.fixture
def reg(monkeypatch):
    for service in (google.GMAIL, google.CALENDAR):
        monkeypatch.setattr(service, "read", lambda: dict(email="test@example.org", refresh_token="fake"))
        monkeypatch.setattr(service, "token", None)
    monkeypatch.setattr(oauth, "exchange", lambda data: dict(access_token="fake", expires_in=3600))
    r = Registry(Policy(Settings(), Mock(return_value=True)))
    install(r)
    return r


def run(r, tool, **args):
    return r.execute(Call(name=tool, arguments=args), "Test", Event())


def test_unconnected_services_invisible(monkeypatch):
    monkeypatch.setattr(oauth.Service, "read", lambda *_: {})
    r = Registry(Policy(Settings(), None))
    install(r)
    assert not r.tools


@pytest.mark.parametrize("action", ["brouillon", "envoyer"])
def test_message_envelope_and_consent(action, reg, monkeypatch):
    draft = action == "brouillon"
    request = Mock(return_value=httpx.Response(200, json={"id": "abc", "message": {"id": "m"}}))
    monkeypatch.setattr(httpx, "request", request)
    args = dict(destinataire="ami@example.org", objet="Réunion", texte="À bientôt !", action=action)
    reg.policy.confirm.return_value = False
    assert run(reg, "rediger_courriel", **args).code == "denied"
    request.assert_not_called()
    reg.policy.confirm.return_value = True
    result = run(reg, "rediger_courriel", **args)
    assert result.ok and result.private
    preview = confirmation_text(*reg.policy.confirm.call_args.args)
    assert all(
        value in preview for value in ("test@example.org", "ami@example.org", "Réunion", "À bientôt !")
    )
    assert ("Envoyer" in preview) != draft
    assert request.call_count == 1
    assert request.call_args.args == ("POST", google.GMAIL.base + ("drafts" if draft else "messages/send"))
    body = request.call_args.kwargs["json"]
    serialized = base64.urlsafe_b64decode((body["message"] if draft else body)["raw"])
    mail = message_from_bytes(serialized, policy=policy.default)
    assert mail["To"] == args["destinataire"] and mail["Subject"] == args["objet"]
    assert mail.get_content().strip() == args["texte"] and not mail["Bcc"]


@pytest.mark.parametrize(
    "extra",
    [
        dict(destinataire="a@b.fr\nBcc: c@d.fr"),
        dict(objet="ok\nBcc: c@d.fr"),
        dict(texte="mon mot de passe est..."),
        dict(texte="test\u202e"),
        dict(action="publier"),
    ],
)
def test_mail_guardrails(reg, monkeypatch, extra):
    request = Mock()
    monkeypatch.setattr(httpx, "request", request)
    args = dict(destinataire="a@b.fr", objet="Test", texte="Test")
    assert not run(reg, "rediger_courriel", **(args | extra)).ok
    reg.policy.confirm.assert_not_called()
    request.assert_not_called()


def test_no_replay_after_uncertain_send(reg, monkeypatch):
    request = Mock(side_effect=httpx.ReadTimeout("timeout"))
    monkeypatch.setattr(httpx, "request", request)
    result = run(
        reg,
        "rediger_courriel",
        destinataire="ami@example.org",
        objet="Objet",
        texte="Bonjour",
        action="envoyer",
    )
    assert result.code == "unverified" and request.call_count == 1


def test_recheck_account_before_network(reg, monkeypatch):
    def approve(*_):
        monkeypatch.setattr(google.CALENDAR, "read", lambda: {"email": "other@example.org"})
        return True

    reg.policy.confirm = approve
    request = Mock()
    monkeypatch.setattr(httpx, "request", request)
    assert run(reg, "lire_agenda", jour="demain").code == "denied"
    request.assert_not_called()


def test_agenda_dates_and_insert(reg, monkeypatch):
    rows = []

    def rest(method, url, **options):
        assert url == google.CALENDAR.base + "events"
        if method == "POST":
            rows.append(options["json"])
            return httpx.Response(200, json=dict(**rows[0], id="meeting", status="confirmed"))
        assert options["params"]["timeMin"][:10] == (date.today() + timedelta(days=1)).isoformat()
        return httpx.Response(200, json={"items": rows})

    monkeypatch.setattr(httpx, "request", rest)
    args = dict(jour="demain", heure="14:15", titre="Atelier", minutes=45)
    assert run(reg, "creer_evenement", **args).ok
    assert rows[0]["start"]["dateTime"][11:16] == "14:15"
    assert rows[0]["end"]["dateTime"][11:16] == "15:00"
    assert "Atelier" in confirmation_text(*reg.policy.confirm.call_args.args)
    assert "Atelier" in run(reg, "lire_agenda", jour="demain").text


def test_compose_across_services_and_pc(reg, monkeypatch):
    from ava.tools import windows

    windows.install(reg)
    api = Mock(
        side_effect=[
            httpx.Response(200, json={"messages": [{"id": "123"}]}),
            httpx.Response(
                200,
                json={
                    "snippet": "Réunion à 11 h",
                    "payload": {"headers": [{"name": "Subject", "value": "Planning"}]},
                },
            ),
            httpx.Response(200, json={"id": "d", "message": {"id": "m"}}),
        ]
    )
    monkeypatch.setattr(httpx, "request", api)

    def call(name, **args):
        return {"tool_calls": [dict(function=dict(name=name, arguments=args))]}

    class Brain:
        def select(self, *_):
            return dict(mode="compose", familles=["gmail", "ordinateur"])

        def chat(self, messages, tools):
            observations = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
            if not observations:
                return call("lire_courriels", recherche="Planning")
            if len(observations) == 1:
                return call("systeme", info="heure")
            if len(observations) == 2:
                return call(
                    "rediger_courriel",
                    destinataire="ami@example.org",
                    objet="Résumé",
                    texte=observations[0]["donnees"]["messages"][0]["extrait"]
                    + " "
                    + observations[1]["valeur"],
                )
            return {"content": "fin"}

    a = Agent(reg, Brain())
    answer = a.ask("Lis le planning puis prépare un brouillon avec l’heure.")
    assert "Brouillon créé" in answer and "Réunion à 11 h" in reg.policy.confirm.call_args.args[1]["texte"]
    assert a.last_private and not a.history and api.call_count == 3


def test_oauth_local_callback_rejects_wrong_state(monkeypatch):
    replies = []

    def open_browser(url):
        params = parse_qs(urlsplit(url).query)

        def browser():
            for value in ("wrong", params["state"][0]):
                result = httpx.get(
                    params["redirect_uri"][0], params=dict(code="ok", state=value), trust_env=False
                )
                replies.append(result.status_code)

        nonlocal worker
        worker = Thread(target=browser)
        worker.start()

    worker = None
    monkeypatch.setattr(oauth.os, "startfile", open_browser)
    assert oauth.callback({}, Event())[0] == "ok"
    worker.join(3)
    assert replies == [400, 200]


def test_oauth_pkce_windows_vault_and_refresh(tmp_path, monkeypatch):
    svc = oauth.Service("test-" + secrets.token_hex(8), "Test", ["gmail.readonly"], "unused", None)
    path = tmp_path / "oauth.json"
    path.write_text(
        json.dumps(
            dict(
                installed=dict(
                    client_id="test.apps.googleusercontent.com",
                    client_secret="fixture",
                    token_uri="https://invalid.example",
                )
            )
        )
    )
    callback = Mock(return_value=("abc", "http://127.0.0.1:1234/"))
    monkeypatch.setattr(oauth, "callback", callback)
    monkeypatch.setattr(
        httpx,
        "get",
        Mock(return_value=httpx.Response(200, json=dict(email="test@example.org", email_verified=True))),
    )
    exchange = Mock(
        return_value=dict(access_token="t", expires_in=3600, scope=" ".join(svc.scopes), refresh_token="r")
    )
    monkeypatch.setattr(oauth, "exchange", exchange)
    try:
        svc.connect(path, Event())
        verifier = exchange.call_args.args[0]["code_verifier"]
        digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        assert callback.call_args.args[0]["code_challenge"] == digest
        assert svc.account() == "test@example.org" and svc.read()["refresh_token"] == "r"
        assert svc.access(svc.account()) == svc.access(svc.account()) == "t"
        assert exchange.call_count == 2
    finally:
        if svc.account():
            svc.disconnect()
    assert not svc.account()


@pytest.mark.skipif(os.getenv("AVA_LIVE_LLM") != "1", reason="Requires local Ollama")
def test_local_qwen_schedules_from_email(reg, monkeypatch, tmp_path):
    from ava.runtime import build
    from ava.storage import Store

    calls = []

    def rest(method, url, **options):
        calls.append((method, url))
        if method == "GET" and url == google.GMAIL.base + "messages":
            return httpx.Response(200, json={"messages": [{"id": "123"}]})
        if method == "GET" and url == google.GMAIL.base + "messages/123":
            return httpx.Response(
                200,
                json={
                    "snippet": "Atelier de sculpture demain à 16h30.",
                    "payload": {"headers": [{"name": "Subject", "value": "Atelier"}]},
                },
            )
        if method == "POST" and url == google.CALENDAR.base + "events":
            return httpx.Response(200, json=dict(**options["json"], id="test", status="confirmed"))
        raise AssertionError("Unexpected API call")

    monkeypatch.setattr(httpx, "request", rest)
    reg.policy.confirm.side_effect = lambda n, args: n in {"lire_courriels", "creer_evenement"}
    a = build(Settings(temperature=0), Store(tmp_path), reg.policy.confirm, confirm_local=True)
    result = a.ask(
        "Lis le dernier mail sur l’atelier. Ajoute cet atelier à mon agenda Google pour 45 minutes à l’heure indiquée, puis indique le niveau de batterie du PC."
    )
    assert "16:30" in result and "Batterie" in result
    assert len(calls) == 3 and calls[-1] == ("POST", google.CALENDAR.base + "events")
    approved = reg.policy.confirm.call_args.args[1]
    assert approved["minutes"] == 45 and approved["jour"] == (date.today() + timedelta(days=1)).isoformat()
