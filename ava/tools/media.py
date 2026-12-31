import asyncio
import os
import time
from typing import Literal
from urllib.parse import quote

import pythoncom

from ..registry import Failure, Percent, Text, Unverified
from ..verification import expect


async def session_action(action, lecteur="", resolve_only=False):
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

    manager = await Manager.request_async()
    from ..permissions import normal

    if lecteur:
        sessions = [
            s for s in manager.get_sessions() if normal(lecteur) in normal(s.source_app_user_model_id)
        ]
        if len(sessions) != 1:
            raise Failure("Lecteur absent ou ambigu.")
        session = sessions[0]
    else:
        session = manager.get_current_session()
    if not session:
        raise Failure("Aucune session multimédia active.")
    if resolve_only:
        return session.source_app_user_model_id
    if not lecteur or session.source_app_user_model_id != lecteur:
        raise PermissionError("La session média a changé.")
    if action == "info":
        meta = await session.try_get_media_properties_async()
        state = session.get_playback_info().playback_status.name
        status = {
            "PLAYING": "en lecture",
            "PAUSED": "en pause",
            "STOPPED": "arrêté",
            "CHANGING": "transition",
            "OPENED": "ouvert",
            "CLOSED": "fermé",
        }.get(state, "état inconnu")
        return f"{meta.title or 'Titre inconnu'} — {meta.artist or 'artiste inconnu'}, {status}."
    method = {"pause": "pause", "play": "play", "next": "skip_next", "previous": "skip_previous"}[action]
    before = await session.try_get_media_properties_async() if action in ("next", "previous") else None
    if not await getattr(session, "try_" + method + "_async")():
        raise Failure("Le lecteur a refusé la commande.")
    for _ in range(8):
        await asyncio.sleep(0.15)
        if action in ("play", "pause"):
            state = session.get_playback_info().playback_status.name
            if state == {"play": "PLAYING", "pause": "PAUSED"}[action]:
                return "Lecture en cours." if action == "play" else "Lecture en pause."
        else:
            now = await session.try_get_media_properties_async()
            if now.title and (now.title, now.artist) != (before.title, before.artist):
                return "Changement de piste observé."
    raise Unverified("Commande transmise, changement de lecture non confirmé.")


def adjust(current, action, valeur):
    if action == "set":
        return valeur
    return max(0, min(100, current + valeur * (1 if action == "up" else -1)))


def install(reg):
    recent = None

    def bind_session(args):
        # Pausing often moves Windows’ default session to a different player.
        # Keep follow-up transport actions with the last acknowledged session.
        target = args["lecteur"] or ""
        if not target and recent and time.monotonic() < recent[1]:
            target = recent[0]
        source = asyncio.run(session_action(args["action"], target, True))
        selected = {**args, "lecteur": source}
        return selected, selected

    reg.prepare["media"] = bind_session

    @reg.tool()
    def media(action: Literal["play", "pause", "next", "previous", "info"], lecteur: str | None = None):
        """Transport du lecteur actif. next avance d’une piste, previous recule d’une piste, play reprend la lecture, pause l’interrompt en conservant la position, info lit le titre et l’artiste. Omettre lecteur sauf si le lecteur est nommé."""
        nonlocal recent
        result = asyncio.run(session_action(action, lecteur))
        if action != "info":
            recent = (lecteur, time.monotonic() + 60)
        return result

    @reg.tool()
    def recherche_catalogue_musical(recherche: Text):
        """Afficher les résultats d'une recherche Spotify sans démarrer la lecture."""
        os.startfile("spotify:search:" + quote(recherche, safe=""))
        return "Recherche transmise à Spotify."

    @reg.tool()
    def volume(action: Literal["get", "set", "up", "down", "mute", "unmute"] = "get", valeur: Percent = 10):
        """Niveau sonore du système, indépendant de la lecture. get mesure le niveau et la sourdine, set fixe un pourcentage, up augmente et down diminue de valeur points. mute désactive la sortie, unmute la réactive. Aucun effet sur la progression du morceau."""
        pythoncom.CoInitialize()
        try:
            from pycaw.pycaw import AudioUtilities

            v = AudioUtilities.GetSpeakers().EndpointVolume
            reg.checkpoint()
            if action in ("mute", "unmute"):
                v.SetMute(int(action == "mute"), None)
                expect(bool(v.GetMute()), action == "mute", "Changement de sourdine")
            elif action != "get":
                target = adjust(round(v.GetMasterVolumeLevelScalar() * 100), action, valeur)
                v.SetMasterVolumeLevelScalar(target / 100, None)
                expect(round(v.GetMasterVolumeLevelScalar() * 100), target, "Volume")
            return f"Volume à {v.GetMasterVolumeLevelScalar() * 100:.0f} %" + (
                ", son coupé." if v.GetMute() else "."
            )
        finally:
            v = None  # Release the endpoint in its COM apartment.
            pythoncom.CoUninitialize()

    @reg.tool()
    def luminosite(action: Literal["get", "set", "up", "down"] = "get", valeur: Percent = 10):
        """Luminosité écran. get lit sans modifier, set fixe le pourcentage, up/down ajustent de valeur points."""
        pythoncom.CoInitialize()
        try:
            import screen_brightness_control as sbc

            current = sbc.get_brightness(display=0)[0]
            if action != "get":
                reg.checkpoint()
                target = max(1, adjust(current, action, valeur))
                sbc.set_brightness(target, display=0)
                expect(sbc.get_brightness(display=0)[0], target, "Luminosité")
            return f"Luminosité à {sbc.get_brightness(display=0)[0]} %."
        finally:
            pythoncom.CoUninitialize()
