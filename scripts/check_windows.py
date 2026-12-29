from threading import Event

from ava.config import Settings
from ava.permissions import Policy
from ava.registry import Call, Registry
from ava.tools import files, media, utilities, windows

if __name__ == "__main__":
    reg = Registry(Policy(Settings(), lambda *_: False))
    for module in (windows, media, files, utilities):
        module.install(reg)
    for name, args in [
        ("systeme", {"info": x}) for x in ("heure", "cpu", "gpu", "batterie", "ram", "disques")
    ] + [
        ("volume", {}),
        ("luminosite", {}),
        ("media", {"action": "info"}),
        ("applications", {"installees": True}),
        ("ouvrir_application", {"nom": "inexistant-1234567"}),
        ("convertir", dict(valeur=1.0, source="km", cible="m")),
    ]:
        r = reg.execute(Call(name=name, arguments=args), "Diagnostic", Event())
        print(
            name,
            r.ok,
            round(r.ms, 2),
            r.text if not r.private and name != "media" else len(r.text),
            flush=True,
        )
