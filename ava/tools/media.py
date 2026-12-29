import asyncio
import os
from typing import Literal
from urllib.parse import quote

import pythoncom

from ..registry import Failure, Percent, Text


async def session_action(action):
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

    manager = await Manager.request_async()
    session = manager.get_current_session()
    if not session:
        raise Failure("Aucune session multimédia active.")
    if action == "info":
        meta = await session.try_get_media_properties_async()
        state = session.get_playback_info().playback_status.name
        status = {"PLAYING": "en lecture", "PAUSED": "en pause", "STOPPED": "arrêté"}.get(state, state)
        return f"{meta.title or 'Titre inconnu'} — {meta.artist or 'artiste inconnu'}, {status}."
    method = {"pause": "pause", "play": "play", "next": "skip_next", "previous": "skip_previous"}[action]
    if not await getattr(session, "try_" + method + "_async")():
        raise Failure("Le lecteur a refusé la commande.")
    return {
        "play": "Lecture demandée.",
        "pause": "Pause demandée.",
        "next": "Piste suivante demandée.",
        "previous": "Piste précédente demandée.",
    }[action]


def adjust(current, action, valeur):
    if action == "set":
        return valeur
    return max(0, min(100, current + valeur * (1 if action == "up" else -1)))


def install(reg):
    @reg.tool()
    def media(action: Literal["play", "pause", "next", "previous", "info"]):
        """Contrôler la session média Windows ou lire titre et artiste."""
        return asyncio.run(session_action(action))

    @reg.tool()
    def spotify(recherche: Text):
        """Afficher les résultats d'une recherche Spotify sans démarrer la lecture."""
        os.startfile("spotify:search:" + quote(recherche, safe=""))
        return "Recherche transmise à Spotify."

    @reg.tool()
    def volume(action: Literal["get", "set", "up", "down", "mute", "unmute"] = "get", valeur: Percent = 10):
        """Volume principal. get lit sans modifier. set fixe le pourcentage, up/down modifient de valeur points, mute/unmute coupent ou rétablissent le son."""
        pythoncom.CoInitialize()
        try:
            from pycaw.pycaw import AudioUtilities

            v = AudioUtilities.GetSpeakers().EndpointVolume
            reg.checkpoint()
            if action in ("mute", "unmute"):
                v.SetMute(int(action == "mute"), None)
            elif action != "get":
                v.SetMasterVolumeLevelScalar(
                    adjust(round(v.GetMasterVolumeLevelScalar() * 100), action, valeur) / 100, None
                )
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
                sbc.set_brightness(max(1, adjust(current, action, valeur)), display=0)
            return f"Luminosité à {sbc.get_brightness(display=0)[0]} %."
        finally:
            pythoncom.CoUninitialize()
