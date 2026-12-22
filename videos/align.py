# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["stable-ts==2.19.1"]
# ///
"""Writes words.json: when each word of a spoken line starts and ends, in seconds of its file.

    uv run videos/align.py

Whisper runs on this machine and only places the approved text on the audio, so the words are the
ones in scenes.json. A word that is said as several ("v1.3.0") takes the time of all of them.
"""

import json
from pathlib import Path

import stable_whisper  # ty: ignore[unresolved-import] it is only in the script's environment

HERE = Path(__file__).parent
SCENES = json.loads((HERE / "scenes.json").read_text(encoding="utf-8"))


def spoken(text: str) -> str:
    """Spell a line for the voice, like `spoken` in src/scenes.ts.

    Returns:
        The line as it was sent to the voice.
    """
    for written, said in sorted(SCENES["say"].items(), key=lambda pair: -len(pair[0])):
        text = text.replace(written, said)
    return text


model = stable_whisper.load_model("small.en")
lines = {}
for video in SCENES["videos"]:
    for number, scene in enumerate(video["scenes"], 1):
        name = f"{video['id']}-{number}"
        audio = str(HERE / f"public/voice/{name}.mp3")
        said = model.align(audio, spoken(scene["voice"]), language="en", verbose=None).all_words()
        words = []
        for word in scene["voice"].split():
            parts, said = said[: len(spoken(word).split())], said[len(spoken(word).split()) :]
            words.append([word, round(parts[0].start, 2), round(parts[-1].end, 2)])
        if said:
            msg = f"{name}: {len(said)} words are left over"
            raise SystemExit(msg)
        lines[name] = words
text = ",\n".join(f"{json.dumps(name)}: {json.dumps(words)}" for name, words in lines.items())
(HERE / "words.json").write_text(f"{{\n{text}\n}}\n", encoding="utf-8")
