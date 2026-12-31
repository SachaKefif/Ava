"""Optional integrations are installed into the same validated, permissioned registry."""

from . import google

SERVICES = (google.GMAIL, google.CALENDAR)


def install(reg):
    for service in SERVICES:
        if service.account():
            service.install(reg)
