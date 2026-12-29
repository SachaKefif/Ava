"""Core Audio endpoint selection. The Windows default input is never opened."""

import ctypes as ct
import re
from dataclasses import dataclass

from ..registry import Failure

BUS = "{A45C254E-DF1C-4EFD-8020-67D146A850E0} 24"
FORM = "{1DA5D803-D492-4EDD-8C23-E0C0FFEE7F0E} 0"
INSTANCE = "{78C34FC8-104A-4ACA-9EA4-524D52996E57} 256"
PARENT = "{4340A6C5-93FA-4706-972C-7B648008A5A7} 8"
BT = re.compile(r"bluetooth|\bBTH[A-Z0-9_]*(?:\\|\b)|hands[ -]?free|mains[ -]?libres|\bhfp\b", re.I)
ARRAY = re.compile(
    r"réseau de micro|matrice de micro|ensemble de micro|microphone array|mic array|intégré|interne|built.in|internal",
    re.I,
)
INTERNAL = {"HDAUDIO", "INTELAUDIO", "ACPI", "ACP", "SDW", "SOUNDWIRE"}
WIRED = INTERNAL | {"USB", "PCI", "HID"}


@dataclass(frozen=True)
class Endpoint:
    id: str
    name: str
    capture: bool
    bluetooth: bool = False
    integrated: bool = False
    transport_known: bool = False

    @property
    def needs_consent(self):
        # Unknown transport is not proof that a headset is safe.
        return self.capture and (self.bluetooth or not (self.transport_known or self.integrated))

    @property
    def label(self):
        if self.integrated:
            return self.name + " · intégré"
        if self.bluetooth:
            return self.name + " · Bluetooth"
        if self.capture and not self.transport_known:
            return self.name + " · type non identifié"
        return self.name


def audio_utilities():
    from pycaw.pycaw import AudioUtilities

    return AudioUtilities


def pnp_ancestors(instance_id):
    """Read the PnP parent chain of an MMDevice software endpoint; no audio activation."""
    if not instance_id:
        return []
    try:
        cfg = ct.WinDLL("cfgmgr32")
        uint = ct.c_uint32
        locate = cfg.CM_Locate_DevNodeW
        locate.argtypes = [ct.POINTER(uint), ct.c_wchar_p, uint]
        locate.restype = uint
        parent = cfg.CM_Get_Parent
        parent.argtypes = [ct.POINTER(uint), uint, uint]
        parent.restype = uint
        get_id = cfg.CM_Get_Device_IDW
        get_id.argtypes = [uint, ct.c_wchar_p, uint, uint]
        get_id.restype = uint
        node = uint()
        if locate(ct.byref(node), instance_id, 0) != 0:
            return []
        result = []
        seen = set()
        for _ in range(24):
            if node.value in seen:
                break
            seen.add(node.value)
            value = ct.create_unicode_buffer(2048)
            if get_id(node, value, len(value), 0) != 0:
                break
            result.append(value.value)
            nxt = uint()
            if parent(ct.byref(nxt), node, 0) != 0:
                break
            node = nxt
        return result
    except (AttributeError, OSError):
        return []


def describe(device, capture):
    props = {str(k).upper(): v for k, v in device.properties.items()}
    name = device.FriendlyName or "Périphérique audio"
    instance = str(props.get(INSTANCE) or "SWD\\MMDEVAPI\\" + device.id)
    parent = str(props.get(PARENT) or "")
    evidence = [str(props.get(BUS) or ""), instance, parent]
    if capture:
        evidence.extend(pnp_ancestors(instance))
        if parent:
            evidence.extend(pnp_ancestors(parent))
    # Windows 11 may expose a single Bluetooth endpoint without "Hands-Free" in
    # its display name. Check device properties and the PnP chain before trusting it.
    bluetooth = bool(BT.search(" ".join([name, *evidence, *map(str, props.values())])))
    # A transport identified only by a generic PCI/USB root ancestor is not enough.
    # Trust the nearest concrete physical adapter, not the root bus of a headset.
    transports = [x.upper().split("\\", 1)[0] for x in evidence if x]
    physical = next((x for x in transports if x in WIRED or x.startswith("BTH")), "")
    known = bluetooth or physical in WIRED
    integrated = (
        capture
        and not bluetooth
        and physical in INTERNAL
        and str(props.get(FORM, "")) != "5"
        and bool(ARRAY.search(name))
    )
    return Endpoint(device.id, name, capture, bluetooth, integrated, known)


def endpoints(capture):
    return [
        describe(d, capture)
        for d in audio_utilities().GetAllDevices(data_flow=int(capture), device_state=1)
    ]


def choose_mic(cfg, devices, pinned_id=None):
    available = [d for d in devices if d.capture]
    if cfg.mic == "integrated":
        candidates = sorted(
            (
                d
                for d in available
                if d.integrated and not d.bluetooth and (not pinned_id or d.id == pinned_id)
            ),
            key=lambda d: d.id,
        )
        if candidates:
            return candidates[0]
        raise Failure("Micro intégré indisponible. Choisissez un micro dans Réglages → Audio.")
    for d in available:
        if d.id == cfg.mic:
            if d.needs_consent and cfg.bluetooth_consent != d.id:
                raise Failure("Confirmez le micro Bluetooth ou non identifié dans Réglages → Audio.")
            return d
    raise Failure("Micro sélectionné déconnecté. En attente de sa reconnexion.")


def speaker_id(cfg):
    if cfg.speaker == "default":
        # Multimedia, not communications. No Windows default device is changed.
        return audio_utilities().GetDeviceEnumerator().GetDefaultAudioEndpoint(0, 1).GetId()
    if not any(d.id == cfg.speaker for d in endpoints(False)):
        raise Failure("Sortie déconnectée. Choisissez une sortie dans Réglages → Audio.")
    return cfg.speaker
