"""
Live microphone transcription using faster-whisper.

Design:
- A sounddevice InputStream fills a raw-audio queue from a background thread.
- A worker thread accumulates ~AUDIO_WINDOW_SECONDS of audio, transcribes that
  window with faster-whisper, and hands the text to a callback.

This "fixed window" approach is deliberately simple and robust for an MVP.
It can occasionally clip a word at a window boundary; that's usually fine
because the LLM summarizer is tolerant of small gaps. Add VAD later if you
want tighter sentence boundaries.
"""

import queue
import threading
import time

import numpy as np
import sounddevice as sd

import config


class LiveTranscriber:
    def __init__(self, on_text):
        """
        on_text: callable(str) invoked with each newly transcribed chunk of text.
        """
        self.on_text = on_text
        self._audio_q: "queue.Queue[np.ndarray]" = queue.Queue()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._model = None

    # -- device selection ---------------------------------------------------
    def _resolve_device(self):
        if not config.INPUT_DEVICE:
            return None  # system default
        for idx, dev in enumerate(sd.query_devices()):
            if (
                dev["max_input_channels"] > 0
                and config.INPUT_DEVICE.lower() in dev["name"].lower()
            ):
                return idx
        print(f"[transcriber] input device '{config.INPUT_DEVICE}' not found; "
              f"using system default.")
        return None

    # -- audio callback -----------------------------------------------------
    def _audio_callback(self, indata, frames, time_info, status):
        if status:
            # Overflow/underflow etc. Not fatal; just note it.
            print(f"[transcriber] audio status: {status}")
        # Copy: indata is reused by PortAudio after the callback returns.
        self._audio_q.put(indata[:, 0].copy())

    # -- model --------------------------------------------------------------
    def _load_model(self):
        from faster_whisper import WhisperModel

        print(f"[transcriber] loading whisper model '{config.WHISPER_MODEL}' "
              f"({config.WHISPER_DEVICE}/{config.WHISPER_COMPUTE_TYPE})...")
        self._model = WhisperModel(
            config.WHISPER_MODEL,
            device=config.WHISPER_DEVICE,
            compute_type=config.WHISPER_COMPUTE_TYPE,
        )
        print("[transcriber] model ready.")

    # -- transcription worker ----------------------------------------------
    def _worker(self):
        window_samples = int(config.SAMPLE_RATE * config.AUDIO_WINDOW_SECONDS)
        buf = np.empty(0, dtype=np.float32)

        while not self._stop.is_set():
            try:
                chunk = self._audio_q.get(timeout=0.25)
            except queue.Empty:
                continue

            buf = np.concatenate([buf, chunk])
            if len(buf) < window_samples:
                continue

            window, buf = buf[:window_samples], buf[window_samples:]
            self._transcribe_window(window)

        # Flush whatever remains when stopping.
        if len(buf) > config.SAMPLE_RATE:  # only if >1s left
            self._transcribe_window(buf)

    def _transcribe_window(self, audio: np.ndarray):
        try:
            segments, _info = self._model.transcribe(
                audio,
                language=config.WHISPER_LANGUAGE,
                vad_filter=True,  # drop silence, reduces hallucinated text
                beam_size=1,      # fast; bump to 5 for accuracy
            )
            text = " ".join(seg.text.strip() for seg in segments).strip()
        except Exception as e:
            print(f"[transcriber] transcription error: {e}")
            return

        if text:
            self.on_text(text)

    # -- lifecycle ----------------------------------------------------------
    def start(self):
        self._load_model()
        device = self._resolve_device()

        worker = threading.Thread(target=self._worker, name="whisper-worker",
                                  daemon=True)
        worker.start()
        self._threads.append(worker)

        self._stream = sd.InputStream(
            samplerate=config.SAMPLE_RATE,
            channels=config.CHANNELS,
            device=device,
            dtype="float32",
            callback=self._audio_callback,
            blocksize=int(config.SAMPLE_RATE * 0.5),  # 0.5s blocks
        )
        self._stream.start()
        print("[transcriber] listening. Speak into your microphone.")

    def stop(self):
        self._stop.set()
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            pass
        for t in self._threads:
            t.join(timeout=5)
