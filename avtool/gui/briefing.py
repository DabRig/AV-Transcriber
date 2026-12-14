"""The BRIEF tab's engine room: a queue of briefs, one at a time, in the background.

LOCAL briefs wait while a transcription batch is running (both would compete
for the same graphics chip). CLAUDE briefs can run at any time. Whatever is
running, the page can always see it in the state snapshot, and the header's
NETWORK readout says ONLINE while text is being sent to Claude or a model is
being downloaded.
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Callable, Optional

from .. import appdata
from ..brief import (ENGINES, BriefOptions, brief_path, brief_types, load_transcript, local_status, make_brief,
                     make_engine, write_brief)
from ..brief_engines import BriefError, choose_local_model, detect_memory, pull_model, start_ollama
from ..writers import done_marker, long_path

MAX_PREVIEW = 60_000

# Demo mode (AVTOOL_DEMO=1, for screenshots and GIFs): a made-up brief is
# "typed out" instead of asking an AI. Names and numbers are fictional.
DEMO_BRIEF = """# Brief — {name}

## Summary
Jordan from Northwind Studio called to plan the launch week for the new PixelForge
app. They agreed on five short reels and one long video, recorded on Monday and
edited on Tuesday. The call ended with a clear plan and one open question about music.

## Who's who
- **Sam (you)** — producer; sure (introduces themself at [0:04]).
- **Jordan Rivera** — marketing lead at Northwind Studio; likely (named by Sam at [0:12]).

## Key points
- Plan the story first and the shots second [0:31].
- Captions on every reel, because most people watch with the sound off [1:02].
- One shared script document for all reels.

## Decisions
- Five vertical reels and one 8-minute video.
- Recording day is **Monday**; editing on **Tuesday**.

## Numbers, dates and money
- Budget: **$4,800** for the week [1:40].
- First reel goes live **Thursday at 9 am**.

## Promises
- Sam sends the draft script to Jordan by **Friday**.
- Jordan confirms the music licence (unclear who pays).

## Next steps
### Sam
- Write the draft script and share it by Friday.
- Book the studio for Monday.
### Others
- **Jordan:** confirm the music licence and the go-live time.

## Open questions
- Who pays for the music licence?
"""


class DemoEngine:
    """Stands in for LOCAL or CLAUDE in demo mode. Not an AI: it types out DEMO_BRIEF."""

    def __init__(self, kind: str):
        from ..brief_engines import CLAUDE_MODEL, LocalModel
        self.online = kind == "claude"
        self.name = kind
        self.context_tokens = 600_000 if self.online else 16384
        self.model = CLAUDE_MODEL if self.online else LocalModel("qwen3:8b", 5.2, 16384, "Qwen3 8B · balanced")

    def complete(self, system, user, max_tokens, on_text, stop):
        name = user.split("\n", 1)[0].removeprefix("Recording: ").strip()
        text = DEMO_BRIEF.replace("{name}", name)
        for _ in range(30):  # "reading" for 3 s, like a real model, before the first word
            if stop.is_set():
                raise BriefError("Stopped.")
            time.sleep(0.1)
        for i in range(0, len(text), 12):
            if stop.is_set():
                raise BriefError("Stopped.")
            on_text(text[i:i + 12])
            time.sleep(0.03)
        return text


class BriefManager:
    def __init__(self, app, engine_factory: Optional[Callable] = None):
        self.app = app                      # the AppState (settings, items, log, running batch)
        self.lock = threading.RLock()
        self.queue: deque[dict] = deque()
        self.stop = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.job: Optional[dict] = None
        self.pace = None  # the running brief's pace tracker: progress and TIME LEFT on demand
        self.last: Optional[dict] = None
        self.local: dict = {"checked": False}
        self.pull: Optional[dict] = None
        demo = bool(os.environ.get("AVTOOL_DEMO"))
        self.engine_factory = engine_factory or ((lambda kind, model="": DemoEngine(kind)) if demo else make_engine)
        self.demo = demo
        self.stop_pull_event = threading.Event()
        self._hint = appdata.key_hint()

    # ---- what the page sees
    def snapshot(self) -> dict:
        with self.lock:
            job = dict(self.job) if self.job else None
            if job and self.pace and job.get("state") == "running":
                job.update(self.pace.now())  # overall, eta, elapsed, phase, estimating
            return {
                "job": job,
                "queue": [q["id"] for q in self.queue],
                "last": dict(self.last) if self.last else None,
                "local": dict(self.local),
                "pull": dict(self.pull) if self.pull else None,
                "claude": {"has_key": bool(self._hint), "hint": self._hint},
                "types": self._types(),
                "online": self.online(),
            }

    def _types(self) -> list:
        """Brief types from brief_prompts.toml, re-read only when the file changes."""
        from ..brief import TEMPLATES
        try:
            mtime = TEMPLATES.stat().st_mtime
        except OSError:
            mtime = None
        if getattr(self, "_types_at", object()) != mtime:
            self._types_cache, self._types_at = brief_types(), mtime
        return self._types_cache

    def online(self) -> bool:
        """True while something is actually using the internet."""
        job, pull = self.job, self.pull
        return bool((job and job.get("engine") == "claude" and job.get("state") == "running")
                    or (pull and pull.get("state") == "running"))

    def busy(self) -> bool:
        return bool(self.job) or bool(self.queue)

    # ---- API key (kept in the per-user app data folder, never in the project)
    def save_key(self, key: str) -> dict:
        if key.strip():
            appdata.save_key(key)
            self.app.add_log("✓ Claude API key saved (in this computer's app data folder)")
        else:
            appdata.delete_key()
            self.app.add_log("Claude API key removed")
        self._hint = appdata.key_hint()
        return {"has_key": bool(self._hint), "hint": self._hint}

    # ---- LOCAL status and the one-time model download
    def check_local(self, start: bool = True) -> None:
        def work():
            if self.demo:
                self.local = {"checked": True, "installed": True, "running": True, "version": "demo",
                              "memory": "Apple silicon · 16 GB unified memory", "model": "qwen3:8b",
                              "model_label": "Qwen3 8B · balanced", "model_size_gb": 5.2, "context": 16384,
                              "model_ready": True}
                return
            try:
                info = local_status(self.app.config.get("brief_local_model") or "", start=start)
            except Exception as exc:  # never crash the app over a status check
                info = {"error": str(exc)}
            info["checked"] = True
            self.local = info
        threading.Thread(target=work, daemon=True).start()

    def start_pull(self) -> dict:
        with self.lock:
            if self.pull and self.pull.get("state") == "running":
                return {"ok": False, "error": "The download is already running."}
            model = choose_local_model(detect_memory(), self.app.config.get("brief_local_model") or "")
            self.pull = {"state": "running", "model": model.name, "size_gb": model.size_gb,
                         "fraction": 0.0, "status": "Starting…"}
        self.app.add_log(f"⇣ Downloading the local brief model {model.name} (about {model.size_gb:g} GB, one time)")

        def work():
            try:
                if not start_ollama():
                    raise BriefError("Ollama isn't installed. Run the 'Set up local AI' script first "
                                     "(see Help › Brief).")

                def progress(fraction: float, status: str) -> None:
                    self.pull.update(fraction=fraction, status=status)

                pull_model(model.name, progress, self.stop_pull_event)
                self.pull.update(state="done", fraction=1.0, status="Ready")
                self.app.add_log(f"✓ Local brief model {model.name} downloaded. LOCAL briefs now work offline.")
            except BriefError as exc:
                self.pull.update(state="failed", status=str(exc))
                self.app.add_log(f"✗ Model download: {exc}")
            self.check_local(start=False)

        self.stop_pull_event = threading.Event()
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "model": model.name, "size_gb": model.size_gb}

    # ---- the queue
    def enqueue(self, item_id: str, engine: Optional[str] = None, auto: bool = False) -> dict:
        settings = self.app.settings
        engine = engine or settings.get("brief_engine", "local")
        if engine not in ENGINES:
            return {"ok": False, "error": "Unknown engine."}
        with self.app.lock:
            item = self.app.items.get(item_id)
        if not item:
            return {"ok": False, "error": "That file isn't in the queue any more."}
        source = Path(item.path)
        marker = done_marker(self.app.out_dir_for(source), source)
        if not marker.exists():
            return {"ok": False, "error": "Transcribe this file first."}
        with self.lock:
            if (self.job and self.job["id"] == item_id) or any(q["id"] == item_id for q in self.queue):
                return {"ok": False, "error": "A brief for this file is already on its way."}
            self.queue.append({
                "id": item_id, "name": item.name, "engine": engine, "auto": auto,
                "json": str(marker), "out_dir": str(self.app.out_dir_for(source)),
                "opts": BriefOptions(brief_type=settings.get("brief_type", "general"),
                                     your_name=settings.get("your_name", ""),
                                     followup=bool(settings.get("brief_followup"))),
            })
            if not self.thread or not self.thread.is_alive():
                self.stop.clear()
                self.thread = threading.Thread(target=self._worker, daemon=True)
                self.thread.start()
        return {"ok": True, "queued": len(self.queue)}

    def request_stop(self) -> None:
        with self.lock:
            self.queue.clear()
            if self.job:
                self.stop.set()
                self.job["label"] = "Stopping…"
        if self.pull and self.pull.get("state") == "running":
            self.stop_pull_event.set()

    def _worker(self) -> None:
        while True:
            with self.lock:
                if not self.queue:
                    self.job = None
                    return
                task = self.queue.popleft()
                self.stop.clear()
                self.job = {"id": task["id"], "name": task["name"], "engine": task["engine"],
                            "state": "waiting", "step": 0, "steps": 1, "fraction": 0.0,
                            "label": "Waiting…", "preview": "", "started": time.time()}
            # LOCAL waits for a running transcription batch: they'd share the GPU.
            while task["engine"] == "local" and self.app.running and not self.stop.is_set():
                self.job["label"] = "Waiting for the transcription to finish…"
                time.sleep(0.5)
            self._run(task)

    def _run(self, task: dict) -> None:
        job = self.job
        name, kind = task["name"], task["engine"]
        try:
            if self.stop.is_set():
                raise BriefError("Stopped.")
            job.update(state="running", label="Getting ready…")
            engine = self.engine_factory(kind, self.app.config.get("brief_local_model") or "")
            if kind == "claude":
                self.app.add_log(f"⇡ {name}: sending the transcript text (not the audio) to Claude…")
            else:
                self.app.add_log(f"✎ {name}: writing a brief on this computer (LOCAL)…")
            transcript = load_transcript(Path(task["json"]))

            def progress(info: dict) -> None:
                if "pace" in info:
                    self.pace = info["pace"]
                    return
                job.update({k: v for k, v in info.items() if k in ("step", "steps", "label", "fraction")})
                if "preview" in info:
                    job["preview"] = info["preview"][-MAX_PREVIEW:]

            text = make_brief(transcript, engine, task["opts"], progress, self.stop)
            path = write_brief(Path(task["out_dir"]), transcript.name, text)
            seconds = time.time() - job["started"]
            self.app.add_log(f"✓ Brief ready: {path.name} ({seconds:.0f} s)")
            self.last = {"id": task["id"], "ok": True, "path": str(path), "engine": kind}
        except BriefError as exc:  # one failed brief never stops the next one
            stopped = self.stop.is_set()
            msg = "Stopped." if stopped else str(exc)
            self.app.add_log(("■ " if stopped else "✗ ") + f"Brief for {name}: {msg}")
            self.last = {"id": task["id"], "ok": False, "error": msg, "engine": kind, "stopped": stopped}
        except Exception as exc:
            self.app.add_log(f"✗ Brief for {name}: unexpected error: {exc}")
            self.last = {"id": task["id"], "ok": False, "error": f"Unexpected error: {exc}", "engine": kind}
        finally:
            with self.lock:
                self.job = None
                self.pace = None

    # ---- reading a finished brief
    def read(self, item_id: str) -> dict:
        with self.app.lock:
            item = self.app.items.get(item_id)
        if not item:
            raise KeyError("Unknown file")
        source = Path(item.path)
        path = brief_path(self.app.out_dir_for(source), source)
        transcribed = done_marker(self.app.out_dir_for(source), source).exists()
        real = long_path(path)
        if not real.exists():
            return {"id": item_id, "name": item.name, "exists": False, "transcribed": transcribed,
                    "path": str(path)}
        return {"id": item_id, "name": item.name, "exists": True, "transcribed": transcribed,
                "path": str(path), "text": real.read_text(encoding="utf-8"),
                "modified": real.stat().st_mtime}
