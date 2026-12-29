"""Download only local speech assets. No Hugging Face login required."""

import argparse
import hashlib
import json
import subprocess
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--root", type=Path, default=Path(r"D:\Ava\models"))
parser.add_argument("--whisper", choices=["tiny", "base", "small", "medium", "large-v3"], default="base")
args = parser.parse_args()
root = args.root
root.mkdir(parents=True, exist_ok=True)


def fetch(url, dest, digest=None):
    if dest.exists() and (not digest or sha(dest) == digest):
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["curl.exe", "--retry", "5", "-fsSL", "--connect-timeout", "20", "-o", str(tmp), url], check=True
    )
    if digest and sha(tmp) != digest:
        raise ValueError(f"Hash mismatch: {dest}")
    tmp.replace(dest)
    print("OK", dest, flush=True)
    return dest


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def vosk(name):
    if (root / name / "am/final.mdl").exists() and (root / name / ".ready").exists():
        return
    archive = fetch(f"https://alphacephei.com/vosk/models/{name}.zip", root / (name + ".zip"))
    with zipfile.ZipFile(archive) as z:
        if any(not (root / f).resolve().is_relative_to((root / name).resolve()) for f in z.namelist()):
            raise ValueError(name)
        z.extractall(root)
    (root / name / ".ready").touch()


def hf(repo, paths, folder):
    meta = json.loads(
        subprocess.check_output(
            ["curl.exe", "-fsSL", "--retry", "4", f"https://huggingface.co/api/models/{repo}?blobs=true"]
        )
    )
    for p in paths:
        f = next(f for f in meta["siblings"] if f["rfilename"] == p)
        out = root / folder / Path(p).name
        if p.endswith("MODEL_CARD"):
            out = out.with_name(p.split("/")[2] + ".license.txt")
        fetch(
            f"https://huggingface.co/{repo}/resolve/{meta['sha']}/{p}", out, f.get("lfs", {}).get("sha256")
        )
        if out.stat().st_size != f["size"]:
            raise ValueError(p)


def voice(spec):
    _, locale, speaker = spec.split("/")
    base = f"{spec}/medium/"
    prefix = f"{base}{locale}-{speaker}-medium.onnx"
    hf("rhasspy/piper-voices", [prefix + ".json", prefix, base + "MODEL_CARD"], "voices")


with ThreadPoolExecutor(4) as pool:
    jobs = [pool.submit(vosk, "vosk-model-small-fr-0.22")]
    jobs.append(pool.submit(voice, "fr/fr_FR/siwis"))
    jobs.append(
        pool.submit(
            hf,
            "Systran/faster-whisper-" + args.whisper,
            ["config.json", "tokenizer.json", "vocabulary.txt", "model.bin"],
            "whisper-" + args.whisper,
        )
    )
    for job in jobs:
        job.result()
