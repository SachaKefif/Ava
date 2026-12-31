import asyncio
import ctypes
import time
import wave
from pathlib import Path

from winrt.windows.foundation import Uri
from winrt.windows.media import MediaPlaybackType
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
from winrt.windows.media.core import MediaSource
from winrt.windows.media.playback import MediaPlaybackItem, MediaPlaybackList, MediaPlayer


async def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Ava.Test.Player")
    manager = await Manager.request_async()
    ids = {s.source_app_user_model_id for s in manager.get_sessions()}
    if "Ava.Test.Player" in ids:
        raise RuntimeError("Lecteur de test déjà ouvert")
    import tempfile

    temp_audio = tempfile.TemporaryDirectory(dir=Path(".cache").resolve(), ignore_cleanup_errors=True)
    root = Path(temp_audio.name)
    p = MediaPlayer()
    p.is_muted = True
    playlist = MediaPlaybackList()
    try:
        for i in range(3):
            dst = root / f"ava-silence-{i}.wav"
            with wave.open(str(dst), "wb") as f:
                f.setparams((1, 2, 16000, 0, "NONE", ""))
                f.writeframes(bytes(32000 * 120))
            it = MediaPlaybackItem(MediaSource.create_from_uri(Uri(dst.as_uri())))
            prop = it.get_display_properties()
            prop.type = MediaPlaybackType.MUSIC
            prop.music_properties.title = "Ava test " + str(i)
            it.apply_display_properties(prop)
            playlist.items.append(it)
        p.source = playlist
        p.play()
        await asyncio.sleep(1.6)
        test_id = "Ava.Test.Player"
        assert test_id not in ids
        session = next(x for x in manager.get_sessions() if x.source_app_user_model_id == test_id)
        import tempfile
        import threading

        from ava.config import Settings
        from ava.registry import Call
        from ava.runtime import build
        from ava.storage import Store

        with tempfile.TemporaryDirectory() as temp:

            def confirm(name, args):
                print("cible", args.get("lecteur") == test_id, args.get("action"), flush=True)
                return name == "media" and args.get("lecteur") == test_id and args["action"] == expected

            actions = []

            def trace(k, v):
                if k == "call":
                    actions.append(v[0])
                    if v[0] == "media":
                        print(
                            "proposition",
                            v[1]["action"],
                            "ciblé" if v[1].get("lecteur") else "automatique",
                            flush=True,
                        )
                if k == "tool":
                    print(v.name, v.code, flush=True)
                if k == "route":
                    print(v, flush=True)

            agent = build(Settings(temperature=0), Store(Path(temp)), confirm, trace, confirm_local=True)
            scores = []
            for request, expected, index, mode in [
                ("Passe à la musique suivante.", "next", 1, "PLAYING"),
                ("Reviens au titre précédent.", "previous", 0, "PLAYING"),
                ("Mets la musique en pause.", "pause", 0, "PAUSED"),
                ("Relance la lecture.", "play", 0, "PLAYING"),
                ("J’en ai assez de ce morceau, passe au suivant.", "next", 1, "PLAYING"),
                ("C’était mieux avant, tu peux remettre le morceau précédent ?", "previous", 0, "PLAYING"),
                ("Change de musique, celle-ci ne me plaît pas.", "next", 1, "PLAYING"),
                ("Retourne à la chanson d’avant.", "previous", 0, "PLAYING"),
                ("Tu peux suspendre le morceau en cours ?", "pause", 0, "PAUSED"),
                ("Remets la musique, s’il te plaît.", "play", 0, "PLAYING"),
                ("Musique suivante.", "next", 1, "PLAYING"),
                ("Passe au morceau d’après.", "next", 2, "PLAYING"),
                ("Retourne au morceau précédent.", "previous", 1, "PLAYING"),
                ("Mets la suivante.", "next", 2, "PLAYING"),
                ("Reviens en arrière d’une chanson.", "previous", 1, "PLAYING"),
                ("Encore une fois dans le même sens.", "previous", 0, "PLAYING"),
            ]:
                actions.clear()
                if len(scores) < 13:
                    agent.history.clear()
                    agent.pending = None
                t = time.monotonic()
                await asyncio.to_thread(agent.ask, request)
                observed = (playlist.current_item_index, session.get_playback_info().playback_status.name)
                ok = observed == (index, mode) and "media" in actions
                print(request, actions, observed, ok, round(time.monotonic() - t, 2), flush=True)
                scores.append(ok)
                if not ok:
                    result = await asyncio.to_thread(
                        agent.reg.execute,
                        Call(name="media", arguments={"action": expected, "lecteur": test_id}),
                        request,
                        threading.Event(),
                    )
                    print(
                        "diagnostic natif",
                        result.code,
                        playlist.current_item_index,
                        session.get_playback_info().playback_status.name,
                        flush=True,
                    )
            print(sum(scores), "/", len(scores))
            assert all(scores)
    finally:
        p.pause()
        p.close()
        temp_audio.cleanup()


asyncio.run(main())
