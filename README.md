# Libra-TTS conversations

Commit Hindi dialogue scripts and generate two-voice MP3s with [Libra-TTS][libra]. The first conversation, **ताज महल की सैर**, follows two friends talking about a visit to the Taj Mahal. Its script is in [conversations/taj-mahal.json](conversations/taj-mahal.json). The workflow writes the approximately two-minute recording to `audio/taj-mahal.mp3`.

## Generate a conversation through GitHub

1. Create or edit a UTF-8 JSON file in `conversations/` with a lowercase, hyphen-separated filename.
2. Set `language` to `hi`. Add turns with speaker `a` (Nina) or `b` (Jon). Set `target_seconds` if you want to adjust speech tempo to a target duration. Otherwise, the audio keeps its natural pacing.
3. Push or merge to `main`. In **Actions → Generate conversation audio**, the job renders each missing or changed MP3 and commits it to `audio/` on `main`. GitHub's built-in workflow token pushes the audio without starting another run.

```json
{
  "title": "आगरा की सैर",
  "language": "hi",
  "turns": [
    {"speaker": "a", "text": "क्या तुम कभी आगरा गए हो?"},
    {"speaker": "b", "text": "हाँ, मैंने वहाँ ताज महल देखा है।"}
  ]
}
```

The repository must allow Actions to run and the workflow token to push to `main`. If a branch rule blocks the bot, review the rule before rerunning the job. The workflow can also be run manually on `main`.

## Develop and render locally

Use Python 3.12, FFmpeg and FFprobe. The CPU version downloads about 1.75 GB of model weights from Hugging Face on the first render.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/render.py --validate
.venv/bin/python scripts/render.py
```

[libra]: https://github.com/ekambrar100/Libra-TTS
