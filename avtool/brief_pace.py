"""TIME LEFT and progress for a brief.

A brief is one or more steps (read a part, write its notes … write the brief).
Each step has two phases:

  reading  the AI takes in the prompt; nothing appears yet. On a modest
           graphics card, with the model still loading, this can be most of the wait.
  writing  words appear.

The pace tracker estimates each phase from the computer's measured speeds
(tokens per second), which are remembered between runs in the app data folder
(brief_speeds.json). Before the first run it uses cautious defaults and says
"estimating". The app asks it for the progress at every screen update, so the
bar keeps moving while the AI reads, not only when words arrive.
"""

from __future__ import annotations

import json
import math
import threading
import time
from typing import Callable, Optional

CHARS_PER_TOKEN = 3.0

# (reading tokens/s, writing tokens/s, seconds of overhead per request)
DEFAULTS = {
    "local": (250.0, 15.0, 6.0),     # a mid-range graphics card; the first request also loads the model
    "claude": (3000.0, 60.0, 8.0),   # Claude thinks before it writes; that counts as reading
}
BLEND = 0.5  # share of a new measurement in the remembered speed


def _speeds_path():
    from .appdata import app_data_dir
    return app_data_dir() / "brief_speeds.json"


def load_speeds(key: str) -> Optional[dict]:
    try:
        return json.loads(_speeds_path().read_text(encoding="utf-8")).get(key)
    except (OSError, ValueError, RuntimeError):
        return None


def save_speeds(key: str, speeds: dict) -> None:
    try:
        path = _speeds_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data[key] = speeds
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".partial")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(path)
    except (OSError, RuntimeError):
        pass  # remembering speeds is a nice-to-have


class Pace:
    """Thread-safe: the brief runs in one thread, the screen asks from another."""

    def __init__(self, engine, clock: Callable[[], float] = time.time, remember: bool = True):
        kind = "claude" if getattr(engine, "online", False) else "local"
        read, write, overhead = DEFAULTS[kind]
        self.key = getattr(engine, "speed_key", "") or kind
        self.remember = remember and bool(getattr(engine, "speed_key", ""))
        saved = load_speeds(self.key) if self.remember else None
        self.known = bool(saved)
        self.read_tps = float((saved or {}).get("read", read))
        self.write_tps = float((saved or {}).get("write", write))
        self.overhead = overhead
        self.clock = clock
        self.lock = threading.Lock()
        self.plan: list[tuple[float, float]] = []   # (reading tokens, expected writing tokens) per step
        self.step = 0                                # 0-based index of the current step
        self.started = clock()
        self.step_started: Optional[float] = None
        self.first_word: Optional[float] = None
        self.chars = 0
        self.engine = engine

    # ---- the brief tells us what is happening
    def set_plan(self, steps: list[tuple[float, float]]) -> None:
        with self.lock:
            self.plan = [(float(r), float(w)) for r, w in steps]

    def add_steps(self, steps: list[tuple[float, float]], before_last: bool = True) -> None:
        with self.lock:
            at = len(self.plan) - 1 if before_last and self.plan else len(self.plan)
            self.plan[at:at] = [(float(r), float(w)) for r, w in steps]

    def start_step(self, index: int, read_tokens: float) -> None:
        with self.lock:
            self.step = index
            while len(self.plan) <= index:
                self.plan.append((read_tokens, 600.0))
            self.plan[index] = (float(read_tokens), self.plan[index][1])
            self.step_started, self.first_word, self.chars = self.clock(), None, 0

    def on_text(self, piece: str) -> None:
        with self.lock:
            if piece == "\x00reset":
                self.first_word, self.chars = None, 0
                return
            if self.first_word is None:
                self.first_word = self.clock()
            self.chars += len(piece)

    def end_step(self) -> None:
        """Learn from what the engine measured, so later steps and runs estimate better."""
        stats = getattr(self.engine, "last_stats", None) or {}
        with self.lock:
            read_s, write_s = stats.get("read_seconds") or 0, stats.get("write_seconds") or 0
            if read_s > 0.2 and stats.get("read_tokens"):
                measured = max(stats["read_tokens"] / max(read_s - self.overhead * 0.5, 0.2), 1.0)
                self.read_tps = measured if not self.known else self.read_tps + BLEND * (measured - self.read_tps)
            if write_s > 0.2 and stats.get("write_tokens"):
                measured = max(stats["write_tokens"] / write_s, 0.5)
                self.write_tps = measured if not self.known else self.write_tps + BLEND * (measured - self.write_tps)
            if read_s or write_s:
                self.known = True
                if self.remember:
                    save_speeds(self.key, {"read": round(self.read_tps, 1), "write": round(self.write_tps, 2)})
            self.step_started = None

    # ---- the screen asks how far along we are
    def _step_seconds(self, read_tokens: float, write_tokens: float) -> tuple[float, float]:
        return self.overhead + read_tokens / self.read_tps, write_tokens / self.write_tps

    def now(self) -> dict:
        with self.lock:
            t = self.clock()
            elapsed = t - self.started
            remaining = 0.0
            phase = "reading"
            if self.plan and self.step < len(self.plan):
                read_tokens, write_tokens = self.plan[self.step]
                read_s, write_s = self._step_seconds(read_tokens, write_tokens)
                in_step = t - (self.step_started or t)
                if self.first_word is None:
                    # Still reading. If it takes longer than expected, expect a bit more.
                    remaining += max(read_s - in_step, read_s * 0.1, 1.0) + write_s
                else:
                    phase = "writing"
                    writing_for = t - self.first_word
                    done_tokens = self.chars / CHARS_PER_TOKEN
                    rate = done_tokens / writing_for if writing_for > 3 and done_tokens > 20 else self.write_tps
                    remaining += max(write_tokens - done_tokens, write_tokens * 0.05) / max(rate, 0.5)
                for r, w in self.plan[self.step + 1:]:
                    a, b = self._step_seconds(r, w)
                    remaining += a + b
            fraction = elapsed / (elapsed + remaining) if elapsed + remaining > 0 else 0.0
            # Before any measurement on this computer, a time left would be a guess.
            estimating = not self.known and self.first_word is None
            return {"elapsed": round(elapsed, 1), "eta": None if estimating else math.ceil(remaining),
                    "overall": round(min(fraction, 0.99), 4), "phase": phase, "estimating": estimating}
