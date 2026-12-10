# Live Meeting Notes 🎙️ → 🧠 → 📓

Turn any meeting — in-person or online (Zoom, Google Meet, Teams) — into
live, structured Obsidian notes. **100% offline. Runs on your PC.**

```
🎙️ Microphone → faster-whisper → transcript buffer → 🧠 Ollama → 📓 Obsidian .md (live)
```

Every few seconds, Whisper transcribes what it hears. Every ~45 seconds, the
new transcript is sent to a local LLM (via Ollama), which extracts:

- **Key points**
- **Decisions**
- **Action items** (with owner + deadline)
- **Questions**

Those get merged (de-duplicated) into a Markdown note that updates **live**
inside Obsidian while you're still in the meeting.

## Demo

The note keeps rewriting itself while you talk:

```markdown
---
type: meeting
date: 2026-08-16
tags:
  - meeting
---

# Live Meeting — 16 Aug 2026

## 🟢 Live Notes

### Key Points
- Presentation must be ready by Friday
- Group 3 needs to submit report

### Decisions
- Presentation deadline extended to Friday
- Report deadline is Wednesday

### Action Items
- [ ] Submit report — Group 3, due Wednesday
- [ ] Prepare presentation — Group 6, due Friday

### Questions
- Who will handle media coverage?

---

## Live Transcript
[14:03:11] Okay so the presentation needs to be ready by Friday...
[14:03:24] Group 3, don't forget your report is due Wednesday...
```

## Why this stack?

- **Fully offline** — no API keys, no cloud bills, no data leaving your machine
- **Chunked summarization** — the LLM runs on a timer (not per sentence), so it doesn't thrash
- **De-duplication** on both sides (LLM prompt + local check) — the running note doesn't fill with repeats
- **Atomic writes** — Obsidian never reads a half-written file
- **Modular** — swap Whisper size, Ollama model, or summarization frequency freely

## Setup

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

> **Windows:** `sounddevice` ships with PortAudio, no extra install needed.
> If mic capture fails, check **Windows mic privacy permissions**.

### 2. Install + run Ollama

Download from [ollama.com/download](https://ollama.com/download) and install.

Pull a model (choose based on your machine):

```bash
# Recommended for most PCs (~2 GB, fast on CPU)
ollama pull llama3.2:3b

# Heavier, better quality (~4.7 GB)
ollama pull llama3.1
```

Ollama runs as a background service after install.

### 3. Configure

Copy `.env.example` to `.env` and edit:

```bash
copy .env.example .env
```

At minimum, set:

```env
OUTPUT_DIR=C:\Users\YourName\Obsidian\YourVault\Meetings
OLLAMA_MODEL=llama3.2:3b
```

### 4. Run

```bash
python live_meeting.py
```

Speak. Watch the note update live in Obsidian. Press **Ctrl+C** to stop
(it does a final summary pass before saving).

## Capturing online meetings (Zoom, Meet, Teams)

By default, the tool listens to your **microphone**. To capture the *other*
side of a video call, route system audio into a virtual input:

### Windows — VB-Cable (works everywhere)

1. Install [VB-Cable](https://vb-audio.com/Cable/), restart
2. Set your meeting app's audio output to **CABLE Input**
3. In `.env`:
   ```env
   INPUT_DEVICE=CABLE Output
   ```

### Windows — Stereo Mix (if available)

Some sound drivers include a **Stereo Mix** device. Enable it in Sound
Settings → Recording, then in `.env`:

```env
INPUT_DEVICE=Stereo Mix
```

## Configuration reference

All settings live in `config.py` and can be overridden via `.env`.

| Setting | Default | Description |
|---|---|---|
| `WHISPER_MODEL` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3` |
| `WHISPER_DEVICE` | `cpu` | `cpu` or `cuda` (NVIDIA GPU) |
| `WHISPER_COMPUTE_TYPE` | `int8` | `int8` for CPU, `float16` for CUDA |
| `WHISPER_LANGUAGE` | `en` | ISO code or empty for auto-detect |
| `AUDIO_WINDOW_SECONDS` | `7` | Audio buffer size per transcription pass |
| `INPUT_DEVICE` | *(default)* | Mic device name substring |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama API endpoint |
| `OLLAMA_MODEL` | `llama3.1` | Any model you've `ollama pull`ed |
| `SUMMARIZE_INTERVAL_SECONDS` | `45` | How often the LLM re-summarizes |
| `MIN_NEW_CHARS_TO_SUMMARIZE` | `80` | Skip LLM if less new text than this |
| `OUTPUT_DIR` | `~/MeetingNotes` | Where notes are written |
| `NOTE_TAGS` | `meeting` | Comma-separated Obsidian tags |

## Performance tuning

**If your PC lags during meetings:**

```env
OLLAMA_MODEL=llama3.2:3b            # smaller, faster LLM
WHISPER_MODEL=tiny                   # smaller, faster transcription
SUMMARIZE_INTERVAL_SECONDS=90        # summarize less often
```

**If you have an NVIDIA GPU:**

```env
WHISPER_DEVICE=cuda
WHISPER_COMPUTE_TYPE=float16
```

## Project structure

```
├── live_meeting.py    # Entry point — orchestrates threads
├── transcriber.py     # Mic capture + faster-whisper
├── summarizer.py      # Ollama structured JSON extraction
├── note_writer.py     # Markdown rendering + de-duplication
├── config.py          # All settings (env-overridable)
├── requirements.txt   # Python dependencies
├── requirements-dev.txt # Test-only dependencies
├── tests/             # pytest suite (summarizer + note writer)
├── .env.example       # Config template
└── README.md
```

## How it works

1. `sounddevice` opens a mic stream. A background thread fills an audio queue.
2. A worker thread accumulates ~7 seconds of audio, transcribes it with
   faster-whisper (with VAD to skip silence), and appends the text to the note.
3. A separate summarizer thread wakes every 45 seconds, takes whatever new
   transcript has piled up, and asks Ollama to extract structured info as
   strict JSON — while showing it what's already been captured so it doesn't
   repeat itself.
4. New items are merged into the note, atomically written to disk.
5. Obsidian sees the file change and re-renders the note. Live.

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The tests cover the summarizer's JSON parsing and normalization (Ollama calls
are mocked) and the note writer's de-duplication and Markdown rendering. They
don't need a microphone, faster-whisper or a running Ollama. CI runs them on
every push and pull request.

## Roadmap

- [ ] Speaker diarization (label who said what)
- [ ] Agenda detection from calendar invites
- [ ] RAG over previous meetings (*"what did we decide last time?"*)
- [ ] Obsidian dashboard plugin

## License

MIT — see [LICENSE](LICENSE).

## Author

**ishaj306**
