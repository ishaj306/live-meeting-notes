"""
Central configuration for the live meeting notes tool.

Everything you'll usually want to tweak lives here. Environment variables
(optionally from a .env file) override these defaults so you don't have to
edit code for machine-specific paths.
"""

import os
from pathlib import Path

# Load a .env file if python-dotenv is installed (optional, nice to have).
try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass


def _get(name: str, default: str) -> str:
    return os.environ.get(name, default)


# ---------------------------------------------------------------------------
# Audio capture
# ---------------------------------------------------------------------------
# Whisper models are trained on 16 kHz mono audio. Keep this at 16000.
SAMPLE_RATE = 16000
CHANNELS = 1

# How many seconds of audio to accumulate before running one transcription
# pass. Smaller = more "live", but more overhead. 6-8s is a good balance.
AUDIO_WINDOW_SECONDS = float(_get("AUDIO_WINDOW_SECONDS", "7"))

# Optional: pin a specific input device by name substring (e.g. "Microphone").
# Leave empty to use the system default input device.
INPUT_DEVICE = _get("INPUT_DEVICE", "").strip() or None


# ---------------------------------------------------------------------------
# Transcription (faster-whisper)
# ---------------------------------------------------------------------------
# Model sizes: tiny, base, small, medium, large-v3.
# "base" or "small" run comfortably on CPU. Use "small.en" for English-only.
WHISPER_MODEL = _get("WHISPER_MODEL", "small")

# "cpu" or "cuda". compute_type "int8" is fast + light on CPU.
WHISPER_DEVICE = _get("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = _get("WHISPER_COMPUTE_TYPE", "int8")

# Language code (e.g. "en") or None for auto-detect.
WHISPER_LANGUAGE = _get("WHISPER_LANGUAGE", "en").strip() or None


# ---------------------------------------------------------------------------
# Summarization (Ollama)
# ---------------------------------------------------------------------------
OLLAMA_HOST = _get("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = _get("OLLAMA_MODEL", "llama3.1")

# How often (seconds) to send the freshly transcribed text to the LLM for
# structured extraction. Don't set this too low or you'll thrash the model.
SUMMARIZE_INTERVAL_SECONDS = float(_get("SUMMARIZE_INTERVAL_SECONDS", "45"))

# Only summarize once we have at least this many new characters buffered.
MIN_NEW_CHARS_TO_SUMMARIZE = int(_get("MIN_NEW_CHARS_TO_SUMMARIZE", "80"))


# ---------------------------------------------------------------------------
# Output (Obsidian note)
# ---------------------------------------------------------------------------
# Where to write the live-updating note. Point this at a folder inside your
# Obsidian vault to see it update live inside Obsidian.
OUTPUT_DIR = Path(_get("OUTPUT_DIR", str(Path.home() / "MeetingNotes")))

# Extra Obsidian tags appended to the note frontmatter.
NOTE_TAGS = [t.strip() for t in _get("NOTE_TAGS", "meeting").split(",") if t.strip()]
