import inspect
import json
import queue
import threading
import time
from dataclasses import dataclass
from typing import Annotated, get_type_hints

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

from .capabilities import CATALOG, Capability

Text = Annotated[str, Field(min_length=1, max_length=512)]
Percent = Annotated[int, Field(ge=0, le=100)]


class Failure(Exception):
    """Expected, user-facing failure."""


class Unverified(Failure):
    pass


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
    context: dict | None = None

    def observation(self):

        data = {"ok": self.ok, "status": self.code}
        if self.code == "submitted":
            data["verification"] = "Transmission seule. Effet inconnu. Ne pas répéter."
        if self.data is not None:
            data["donnees"] = self.data
        if self.ok and self.name == "chercher_fichiers":
            data["nombre"] = len(self.text.splitlines())
            data["premier"] = "@premier"
        if not self.ok:
            data["consigne"] = {
                "denied": "Refus définitif. Arrêter.",
                "timeout": "Résultat inconnu. Ne pas répéter.",
                "unverified": "Effet non vérifié. Réobserver avant toute décision, ne pas répéter.",
                "unknown": "Choisir un nom parmi les outils disponibles.",
                "error": "Échec technique. Aucun succès confirmé.",
            }.get(self.code, "Vérifier le schéma et corriger les paramètres ou demander une précision.")
            if self.code == "failed" and self.name in {
                "inspecter_interface",
                "agir_controle",
                "saisir",
                "raccourci",
                "fenetre",
                "fermer",
            }:
                data["consigne"] = (
                    "Cible absente, ambiguë, expirée ou modifiée. Observer les fenêtres et réinspecter avec le titre exact."
                )
            if self.name == "suivre_lien" and self.code == "failed":
                data["consigne"] = "D’abord lire page_web, puis choisir un titre de lien exact et unique."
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

    meta: Capability

    def spec(self):
        fields = self.schema.model_json_schema()
        fields.pop("title", None)
        for obj in fields["properties"].values():
            obj.pop("title", None)
        return dict(
            type="function",
            function=dict(
                name=self.fn.__name__,
                description=f"{self.fn.__doc__} Prérequis {self.meta.requires}. Effet {self.meta.effect}. Limite {self.meta.limit}. Risque {self.meta.risk}.",
                parameters=fields,
            ),
        )


class Registry:
    def __init__(self, policy):
        self.policy = policy
        self.tools = {}
        self.prepare = {}
        self.local = threading.local()

    def checkpoint(self):
        if self.local.cancel.is_set() or time.monotonic() > self.local.end:
            raise Cancelled()

    def tool(self, parallel=False, private=False, meta=None):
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
            self.tools[fn.__name__] = Tool(
                fn,
                schema,
                parallel,
                private,
                meta
                or CATALOG.get(fn.__name__)
                or Capability(
                    "extensions", "autorisation", fn.__doc__ or fn.__name__, "locale", "sensible"
                ),
            )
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
            if scope.setdefault("objective", request) != request or scope.get("closed"):
                raise PermissionError("Autorisation expirée.")
            args = self.validate(call)
            tool = self.tools[name]
            from .verification import verify_dispatch, window_target

            preview = args.copy()
            binding = None
            if name in {
                "inspecter_interface",
                "observer_image",
                "fenetre",
                "fermer",
                "saisir",
                "raccourci",
            }:
                binding = window_target(name, args)
                if not self.policy.visible(binding["hwnd"]):
                    raise PermissionError("Hors périmètre.")
                preview.update(binding)
                if name in {"saisir", "raccourci"}:
                    from .tools import editing

                    preview = bounded(
                        lambda: editing.preview(binding, args), self.policy.cfg.tool_timeout, cancel
                    )
            if name == "web":
                from .permissions import normal
                from .tools.files import website

                preview["destination"] = website(
                    self.policy.cfg.bookmarks.get(normal(args["adresse"]), args["adresse"])
                )
            if name in self.prepare:
                args, preview = bounded(
                    lambda: self.prepare[name](args), self.policy.cfg.tool_timeout, cancel
                )
                args = tool.schema.model_validate(args).model_dump()
            if name == "page_web":
                from .tools.browser import page_preview

                preview = page_preview(self, scope)
            if name == "suivre_lien":
                from .tools.browser import link_preview

                preview = link_preview(scope, args)
            if name == "agir_controle":
                from .tools.accessibility import describe

                preview = describe(scope, args)
            self.policy.authorize(
                name, preview, request, routine, observed=bool(scope.get("untrusted")), risk=tool.meta.risk
            )
            timeout = self.policy.cfg.tool_timeout

            def invoke():
                self.local.scope = scope
                self.local.cancel = cancel
                self.local.end = time.monotonic() + timeout
                self.checkpoint()
                if binding and window_target(name, args) != binding:
                    raise PermissionError("La fenêtre autorisée a changé.")
                self.local.binding = binding
                self.local.approved = preview
                self.checkpoint()
                msg = tool.fn(**args)
                if not msg:
                    raise Failure("Résultat non confirmé.")
                return msg if isinstance(msg, Evidence) else Evidence(str(msg), {})

            started = time.perf_counter()
            evidence = bounded(invoke, timeout, cancel)
            result = Result(
                name,
                True,
                evidence.text,
                code=verify_dispatch(name, args),
                private=tool.private,
                data=evidence.data or None,
                context={
                    k: v for k, v in args.items() if k in {"action", "info", "valeur", "nom", "lecteur"}
                }
                if name in {"media", "volume", "luminosite", "ouvrir_application", "fenetre", "systeme"}
                else None,
            )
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
                "Certaines précisions manquent ou sont incorrectes.",
                "invalid " + fields,
                data={"erreurs": errors},
            )
        except PermissionError as e:
            result = Result(name, False, str(e) if not e.errno else "Accès refusé.", "denied")
        except TimeoutError:
            result = Result(name, False, "Délai dépassé, résultat inconnu.", "timeout")
        except Unverified as e:
            result = Result(name, False, str(e), "unverified", private=tool.private)
        except Failure as e:
            result = Result(name, False, str(e), "failed")
        except Exception:
            result = Result(name, False, "Cette opération est momentanément indisponible.", "error")
        result.private |= self.tools[name].private
        result.ms = (time.perf_counter() - started) * 1000
        return result
