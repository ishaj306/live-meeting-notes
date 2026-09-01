"""
Accumulates extracted notes + raw transcript and renders a live-updating
Obsidian-friendly Markdown file.

The MeetingNote object is the single source of truth for the running note.
It de-duplicates items defensively, then writes the whole file atomically on
each update so Obsidian always sees a consistent document.
"""

import os
import threading
from datetime import datetime
from pathlib import Path

import config


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


class MeetingNote:
    def __init__(self, title: str | None = None):
        now = datetime.now()
        self.date_str = now.strftime("%Y-%m-%d")
        self.title = title or f"Live Meeting — {now.strftime('%d %b %Y')}"
        self.started_at = now

        self.key_points: list[str] = []
        self.decisions: list[str] = []
        self.action_items: list[dict] = []
        self.questions: list[str] = []
        self.transcript: list[str] = []

        # Normalized keys already seen, for dedup.
        self._seen_points: set[str] = set()
        self._seen_decisions: set[str] = set()
        self._seen_actions: set[str] = set()
        self._seen_questions: set[str] = set()

        self._lock = threading.Lock()

        config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"{self.date_str} {self.title}".replace(":", "-")
        # Keep filename filesystem-safe.
        fname = "".join(c for c in fname if c not in '<>:"/\\|?*')
        self.path: Path = config.OUTPUT_DIR / f"{fname}.md"

    # -- mutation -----------------------------------------------------------
    def add_transcript(self, text: str):
        with self._lock:
            stamp = datetime.now().strftime("%H:%M:%S")
            self.transcript.append(f"[{stamp}] {text}")

    def merge(self, extracted: dict):
        """Merge a summarizer result, dropping anything already captured."""
        with self._lock:
            for p in extracted.get("key_points", []):
                if _norm(p) not in self._seen_points:
                    self._seen_points.add(_norm(p))
                    self.key_points.append(p)

            for d in extracted.get("decisions", []):
                if _norm(d) not in self._seen_decisions:
                    self._seen_decisions.add(_norm(d))
                    self.decisions.append(d)

            for q in extracted.get("questions", []):
                if _norm(q) not in self._seen_questions:
                    self._seen_questions.add(_norm(q))
                    self.questions.append(q)

            for a in extracted.get("action_items", []):
                key = _norm(a.get("task", ""))
                if key and key not in self._seen_actions:
                    self._seen_actions.add(key)
                    self.action_items.append(a)

    def snapshot_for_prompt(self) -> dict:
        """Return current items so the LLM knows what's already captured."""
        with self._lock:
            return {
                "key_points": list(self.key_points),
                "decisions": list(self.decisions),
                "action_items": list(self.action_items),
                "questions": list(self.questions),
            }

    # -- rendering ----------------------------------------------------------
    def _render(self) -> str:
        tags = "\n".join(f"  - {t}" for t in config.NOTE_TAGS)
        lines = [
            "---",
            "type: meeting",
            f"date: {self.date_str}",
            f"started: {self.started_at.strftime('%H:%M')}",
            f"updated: {datetime.now().strftime('%H:%M:%S')}",
            "tags:",
            tags,
            "---",
            "",
            f"# {self.title}",
            "",
            "## 🟢 Live Notes",
            "",
            "### Key Points",
            "",
        ]
        lines += ([f"- {p}" for p in self.key_points] or ["_(none yet)_"])
        lines += ["", "### Decisions", ""]
        lines += ([f"- {d}" for d in self.decisions] or ["_(none yet)_"])
        lines += ["", "### Action Items", ""]
        if self.action_items:
            for a in self.action_items:
                bits = [a["task"]]
                meta = []
                if a.get("owner"):
                    meta.append(a["owner"])
                if a.get("deadline"):
                    meta.append(f"due {a['deadline']}")
                suffix = f" — {', '.join(meta)}" if meta else ""
                lines.append(f"- [ ] {bits[0]}{suffix}")
        else:
            lines.append("_(none yet)_")
        lines += ["", "### Questions", ""]
        lines += ([f"- {q}" for q in self.questions] or ["_(none yet)_"])
        lines += ["", "---", "", "## Live Transcript", ""]
        lines += (self.transcript or ["_(waiting for audio…)_"])
        lines += [""]
        return "\n".join(lines)

    def write(self):
        with self._lock:
            content = self._render()
        tmp = self.path.with_suffix(".md.tmp")
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, self.path)  # atomic on Windows + POSIX
