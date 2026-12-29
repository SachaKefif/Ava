import inspect
import json
import queue
import threading
import time
from dataclasses import dataclass
from typing import Annotated, get_type_hints

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

Text = Annotated[str, Field(min_length=1, max_length=512)]
Percent = Annotated[int, Field(ge=0, le=100)]


class Failure(Exception):
    """Expected, user-facing failure."""


class Cancelled(Exception):
    pass


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    arguments: dict = Field(default_factory=dict)


@dataclass
class Evidence:
    """Only deliberately bounded, typed observations may cross the model boundary."""

    text: str
    data: dict


@dataclass
class Result:
    name: str
    ok: bool
    text: str
    code: str = "ok"
    ms: float = 0
    private: bool = False

    data: dict | None = None

    def observation(self):

        data = {"ok": self.ok, "status": self.code}
        if self.data is not None:
            data["donnees"] = self.data
        if self.ok and self.name == "chercher_fichiers":
            data["nombre"] = len(self.text.splitlines())
            data["premier"] = "@premier"
        if not self.ok:
            data["consigne"] = {
                "denied": "Refus définitif. Arrêter.",
                "timeout": "Résultat inconnu. Ne pas répéter.",
                "unknown": "Choisir un nom parmi les outils disponibles.",
                "error": "Échec technique. Aucun succès confirmé.",
            }.get(self.code, "Vérifier le schéma et corriger les paramètres ou demander une précision.")
            if self.name == "ouvrir_application" and self.code == "failed":
                data["consigne"] = (
                    "Chercher le vrai nom avec applications(installees=true). Ne pas deviner."
                )
        if self.ok and self.name in {"volume", "luminosite", "calcul", "convertir"}:
            data["valeur"] = self.text[:150]
        if self.ok and self.name == "systeme":
            import re

            data["mesures"] = re.findall(r"\d+(?:[.,]\d+)?(?: %| Gio| MiB)?", self.text)[:16]
            if self.text.startswith(("Batterie à", "Mémoire :", "Le ")) and len(self.text.split(".")) <= 3:
                data["valeur"] = self.text.split(". ")[0]
        return json.dumps(data, ensure_ascii=False)


def bounded(fn, timeout, event):
    q = queue.Queue(1)

    def run():
        try:
            if event.is_set():
                raise Cancelled()
            q.put((True, fn()))
        except Exception as exc:
            q.put((False, exc))

    threading.Thread(target=run, daemon=True).start()
    end = time.monotonic() + timeout
    while not event.is_set():
        try:
            ok, v = q.get(timeout=0.05)
        except queue.Empty:
            if time.monotonic() >= end:
                raise TimeoutError()
        else:
            if ok:
                return v
            raise v
    raise Cancelled()


@dataclass
class Tool:
    fn: object
    schema: type
    parallel: bool
    private: bool

    def spec(self):
        fields = self.schema.model_json_schema()
        fields.pop("title", None)
        for obj in fields["properties"].values():
            obj.pop("title", None)
        return dict(
            type="function",
            function=dict(name=self.fn.__name__, description=self.fn.__doc__, parameters=fields),
        )


class Registry:
    def __init__(self, policy):
        self.policy = policy
        self.tools = {}
        self.local = threading.local()

    def checkpoint(self):
        if self.local.cancel.is_set() or time.monotonic() > self.local.end:
            raise Cancelled()

    def tool(self, parallel=False, private=False):
        def register(fn):
            hints = get_type_hints(fn, include_extras=True)
            fields = {
                k: (hints[k], p.default if p.default != inspect.Parameter.empty else ...)
                for k, p in inspect.signature(fn).parameters.items()
            }
            schema = create_model(
                fn.__name__,
                __config__=ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True),
                **fields,
            )
            self.tools[fn.__name__] = Tool(fn, schema, parallel, private)
            return fn

        return register

    def validate(self, call):
        if call.name not in self.tools:
            raise Failure("Outil inconnu.")
        return self.tools[call.name].schema.model_validate(call.arguments).model_dump()

    def execute(self, call, request, cancel, routine=False, scope=None):
        name = call.name
        started = time.perf_counter()
        try:
            if cancel.is_set():
                raise Cancelled()
            if name not in self.tools:
                return Result(name, False, "Outil inconnu.", "unknown", private=True)
            scope = {} if scope is None else scope
            args = self.validate(call)
            tool = self.tools[name]
            preview = args
            if name == "agir_controle":
                from .tools.accessibility import describe

                preview = describe(scope, args)
            self.policy.authorize(name, preview, request, routine, observed=bool(scope.get("external")))
            timeout = self.policy.cfg.tool_timeout

            def invoke():
                self.local.scope = scope
                self.local.cancel = cancel
                self.local.end = time.monotonic() + timeout
                self.checkpoint()
                msg = tool.fn(**args)
                if not msg:
                    raise Failure("Résultat non confirmé.")
                return msg if isinstance(msg, Evidence) else Evidence(str(msg), {})

            started = time.perf_counter()
            evidence = bounded(invoke, timeout, cancel)
            result = Result(name, True, evidence.text, private=tool.private, data=evidence.data or None)
        except Cancelled:
            raise
        except ValidationError as e:
            fields = ", ".join(
                str(err["loc"][0])
                for err in e.errors()
                if err["loc"] and str(err["loc"][0]) in self.tools[name].schema.model_fields
            )
            errors = [
                {
                    "champ": str(e["loc"][0])
                    if e["loc"] and e["loc"][0] in self.tools[name].schema.model_fields
                    else "inconnu",
                    "erreur": e["type"],
                }
                for e in e.errors()[:5]
            ]
            schema = self.tools[name].schema.model_json_schema()["properties"]
            for error in errors:
                field = schema.get(error["champ"], {})
                error["attendu"] = {
                    k: field[k] for k in ("enum", "type", "minimum", "maximum") if k in field
                }
            result = Result(
                name,
                False,
                "Paramètres invalides : " + fields,
                "invalid " + fields,
                data={"erreurs": errors},
            )
        except PermissionError as e:
            result = Result(name, False, str(e) if not e.errno else "Accès refusé.", "denied")
        except TimeoutError:
            result = Result(name, False, "Délai dépassé, résultat inconnu.", "timeout")
        except Failure as e:
            result = Result(name, False, str(e), "failed")
        except Exception as exc:
            code = getattr(exc, "winerror", None) or getattr(exc, "hresult", None)
            reason = type(exc).__name__ + (f" {code}" if code else "")
            result = Result(name, False, f"{name} indisponible ({reason}).", "error")
        result.ms = (time.perf_counter() - started) * 1000
        return result
