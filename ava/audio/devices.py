"""Sélection des points de terminaison Core Audio, sans indices PortAudio ni micro par défaut."""

import re
from dataclasses import dataclass

from pycaw.pycaw import AudioUtilities

from ..registry import Failure

BUS = "{A45C254E-DF1C-4EFD-8020-67D146A850E0} 24"
FORM = "{1DA5D803-D492-4EDD-8C23-E0C0FFEE7F0E} 0"
BT = re.compile(r"bluetooth|bth(?:hf|enum|le|a2dp|audio|\\)|hands[ -]?free|mains[ -]?libres|\bhfp\b", re.I)
ARRAY = re.compile(r"réseau de micro|microphone array|mic array|intégré|interne|built.in|internal", re.I)


@dataclass(frozen=True)
class Endpoint:
    id: str
    name: str
    capture: bool
    bluetooth: bool = False
    integrated: bool = False

    @property
    def label(self):
        if self.integrated:
            return self.name + " · intégré"
        if self.bluetooth:
            return self.name + " · Bluetooth"
        return self.name


def describe(device, capture):
    props = device.properties
    bus = str(props.get(BUS, "")).upper()
    name = device.FriendlyName or "Périphérique audio"
    bluetooth = bus.startswith("BTH") or bool(BT.search(" ".join([name, *map(str, props.values())])))
    # Seul un micro interne identifié positivement est éligible à l'autosélection.
    integrated = (
        capture
        and not bluetooth
        and bus in {"HDAUDIO", "INTELAUDIO", "ACPI", "ACP"}
        and props.get(FORM) != 5
        and bool(ARRAY.search(name))
    )
    return Endpoint(device.id, name, capture, bluetooth, integrated)


def endpoints(capture):
    return [
        describe(d, capture) for d in AudioUtilities.GetAllDevices(data_flow=int(capture), device_state=1)
    ]


def choose_mic(cfg, devices):
    available = [d for d in devices if d.capture]
    if cfg.mic == "integrated":
        candidates = sorted((d for d in available if d.integrated and not d.bluetooth), key=lambda d: d.id)
        if candidates:
            return candidates[0]
        raise Failure("Micro intégré indisponible. Choisissez un micro dans Réglages → Audio.")
    for d in available:
        if d.id == cfg.mic:
            if d.bluetooth and cfg.bluetooth_consent != d.id:
                raise Failure("Confirmez le micro Bluetooth dans Réglages → Audio.")
            return d
    raise Failure("Micro sélectionné déconnecté. En attente de sa reconnexion.")


def speaker_id(cfg):
    if cfg.speaker == "default":
        return AudioUtilities.GetDeviceEnumerator().GetDefaultAudioEndpoint(0, 1).GetId()
    if not any(d.id == cfg.speaker for d in endpoints(False)):
        raise Failure("Sortie déconnectée. Choisissez une sortie dans Réglages → Audio.")
    return cfg.speaker
