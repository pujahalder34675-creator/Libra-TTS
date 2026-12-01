"""Render new or changed conversation scripts with Libra-TTS on CPU."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "conversations"
OUTPUTS = ROOT / "audio"
MODEL_REPO = "Ekam/Libra-TTS"
MODEL_REVISION = "4a7835ada3d7e2fb59f5e03f20b9d5b8fe60272c"
VOICES = {"a": "nina", "b": "jon"}


def read_script(path):
    if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", path.stem) is None:
        raise ValueError(f"{path.name}: use a lowercase, hyphen-separated filename")

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: expected a JSON object")
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        raise ValueError(f"{path.name}: title must be a nonempty string")
    if data.get("language") != "hi":
        raise ValueError(f"{path.name}: set language to hi for Hindi")

    turns = data.get("turns")
    if not isinstance(turns, list) or not turns:
        raise ValueError(f"{path.name}: turns must be a nonempty array")
    for index, turn in enumerate(turns, start=1):
        if not isinstance(turn, dict) or turn.get("speaker") not in ("a", "b"):
            raise ValueError(f"{path.name}: turn {index} must have speaker a or b")
        if not isinstance(turn.get("text"), str) or not turn["text"].strip():
            raise ValueError(f"{path.name}: turn {index} must have nonempty text")

    duration = data.get("target_seconds")
    if duration is not None and (type(duration) is not int or not 1 <= duration <= 600):
        raise ValueError(f"{path.name}: target_seconds must be an integer in 1–600")
    return data


def source_marker(data):
    digest = hashlib.sha256(Path(__file__).read_bytes())
    digest.update((ROOT / "requirements.txt").read_bytes())
    digest.update(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return f"libra-tts:{digest.hexdigest()}"


def probe(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration:format_tags=comment", "-of", "json", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)["format"]


def current(path, marker):
    if not path.is_file():
        return False
    try:
        info = probe(path)
        return float(info["duration"]) > 0 and info.get("tags", {}).get("comment") == marker
    except (subprocess.CalledProcessError, ValueError, KeyError):
        return False


def load_tts():
    # HTTP downloads work with the same cache on GitHub and in Codex Cloud.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from huggingface_hub import snapshot_download
    from libra_tts import LibraTTS

    print(f"Loading {MODEL_REPO} ({MODEL_REVISION})", flush=True)
    model = snapshot_download(
        MODEL_REPO, revision=MODEL_REVISION, max_workers=2,
        allow_patterns=["config.json", "tokenizer.json", "frontend/*", "onnx/*"],
    )
    return LibraTTS(model=model, backend="onnx", threads=min(4, os.cpu_count() or 1))


def render(tts, data, output, marker):
    import numpy as np

    clips = []
    pause = np.zeros(round(tts.sample_rate * 0.45), dtype=np.float32)
    for index, turn in enumerate(data["turns"], start=1):
        print(f"{output.stem}: turn {index}/{len(data['turns'])}", flush=True)
        clip = tts.synthesize(
            turn["text"], voice=VOICES[turn["speaker"]], lang=data["language"], seed=index,
        )
        if not clip.size or not np.isfinite(clip).all() or not np.any(clip):
            raise ValueError(f"{output.stem}: turn {index} produced no usable speech")
        if clips:
            clips.append(pause)
        clips.append(clip)

    speech = np.concatenate(clips)
    target = data.get("target_seconds")
    tempo = speech.size / (tts.sample_rate * target) if target else 1
    if not 0.5 <= tempo <= 2:
        raise ValueError(f"{output.stem}: adjust the script length to suit {target} seconds")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        wav = Path(directory) / "speech.wav"
        mp3 = Path(directory) / "speech.mp3"
        tts.save(str(wav), speech)
        subprocess.run(
            [
                "ffmpeg", "-nostdin", "-v", "error", "-i", str(wav),
                "-af", f"atempo={tempo:.8f}", "-c:a", "libmp3lame", "-b:a", "96k",
                "-metadata", f"title={data['title']}", "-metadata", f"comment={marker}",
                str(mp3),
            ],
            check=True,
        )
        duration = float(probe(mp3)["duration"])
        if not duration > 0 or (target and abs(duration - target) > 1):
            raise ValueError(f"{output.stem}: unexpected MP3 duration of {duration:.2f} seconds")
        mp3.replace(output)
    print(f"Wrote {output.relative_to(ROOT)} ({duration:.2f} seconds)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", action="store_true", help="Check scripts without loading the model")
    args = parser.parse_args()

    scripts = [(path, read_script(path)) for path in sorted(SOURCES.glob("*.json"))]
    if args.validate:
        print(f"Validated {len(scripts)} conversation scripts")
        return

    pending = []
    for path, data in scripts:
        output = OUTPUTS / f"{path.stem}.mp3"
        marker = source_marker(data)
        if not current(output, marker):
            pending.append((output, data, marker))

    if pending:
        tts = load_tts()
        for output, data, marker in pending:
            render(tts, data, output, marker)
    else:
        print("All conversation audio is current")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
