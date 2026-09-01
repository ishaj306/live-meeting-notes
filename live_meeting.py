"""
Live meeting notes: microphone -> faster-whisper -> Ollama -> Obsidian.

Run:
    python live_meeting.py

Press Ctrl+C to stop. The note keeps updating live in OUTPUT_DIR (point that
at your Obsidian vault). See config.py / README.md for tuning.
"""

import sys
import threading
import time

import config
import summarizer
from note_writer import MeetingNote
from transcriber import LiveTranscriber


class LiveMeeting:
    def __init__(self):
        self.note = MeetingNote()
        self.transcriber = LiveTranscriber(on_text=self._on_text)

        # New transcript text not yet sent to the summarizer.
        self._pending = []
        self._pending_lock = threading.Lock()
        self._stop = threading.Event()

    # -- callbacks ----------------------------------------------------------
    def _on_text(self, text: str):
        print(f"  🎙️  {text}")
        self.note.add_transcript(text)
        with self._pending_lock:
            self._pending.append(text)
        self.note.write()  # keep transcript pane fresh immediately

    def _take_pending(self) -> str:
        with self._pending_lock:
            chunk = " ".join(self._pending).strip()
            self._pending.clear()
        return chunk

    # -- summarizer loop ----------------------------------------------------
    def _summarize_loop(self):
        while not self._stop.is_set():
            # Wait the interval, but wake early on stop.
            self._stop.wait(config.SUMMARIZE_INTERVAL_SECONDS)
            if self._stop.is_set():
                break
            self._run_summary_once()

    def _run_summary_once(self):
        with self._pending_lock:
            preview = " ".join(self._pending).strip()
        if len(preview) < config.MIN_NEW_CHARS_TO_SUMMARIZE:
            return

        new_text = self._take_pending()
        print(f"\n  🧠 summarizing {len(new_text)} chars of new transcript...")
        extracted = summarizer.summarize(new_text, self.note.snapshot_for_prompt())
        before = self._count()
        self.note.merge(extracted)
        self.note.write()
        added = self._count() - before
        print(f"  ✍️  note updated (+{added} new items) -> {self.note.path}\n")

    def _count(self) -> int:
        return (len(self.note.key_points) + len(self.note.decisions)
                + len(self.note.action_items) + len(self.note.questions))

    # -- lifecycle ----------------------------------------------------------
    def run(self):
        print("=" * 60)
        print("  Live Meeting Notes")
        print("=" * 60)

        if not summarizer.check_ollama():
            print("\nFix the Ollama issue above, then re-run. Aborting.")
            sys.exit(1)

        self.note.write()
        print(f"\n  📓 Note: {self.note.path}")
        print(f"  🧠 Ollama model: {config.OLLAMA_MODEL}")
        print(f"  🌀 Summarize every {config.SUMMARIZE_INTERVAL_SECONDS:.0f}s\n")

        summ_thread = threading.Thread(target=self._summarize_loop,
                                       name="summarizer", daemon=True)
        summ_thread.start()

        try:
            self.transcriber.start()
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n\n  ⏹️  Stopping...")
        finally:
            self._stop.set()
            self.transcriber.stop()
            # One final summary pass over anything left over.
            self._run_summary_once()
            self.note.write()
            summ_thread.join(timeout=5)
            print(f"  ✅ Final note saved: {self.note.path}")


if __name__ == "__main__":
    LiveMeeting().run()
