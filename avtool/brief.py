"""BRIEF: turn a finished transcript into a short brief (<file>.brief.md).

A brief has a summary, who's who, key points, decisions, numbers, promises,
next steps per person (the user's first), open questions and, if wanted, a
follow-up message. The wording comes from brief_prompts.toml (easy to edit).

The WHOLE transcript is always read. If it fits the engine's context in one
go, the engine reads it in one go. If not, it is cut into overlapping parts;
each part becomes notes, and the notes are combined into the brief (notes
that are still too long are merged first). Every line of the transcript is in
at least one part — see tests/test_brief.py.

    python -m avtool.brief --setup                 # set up LOCAL (Ollama + model)
    python -m avtool.brief --status                # what is ready
    python -m avtool.brief interview.mov.json      # make a brief (LOCAL)
    python -m avtool.brief interview.mov.json --engine claude --type client
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from .brief_engines import (BriefError, ClaudeEngine, ContextOverflow, OllamaEngine, choose_local_model,
                            detect_memory, has_model, installed_models, ollama_version, pull_model,
                            start_ollama)
from .timefmt import human_duration
from .writers import _write_text, long_path

PROJECT_DIR = Path(__file__).resolve().parent.parent
TEMPLATES = PROJECT_DIR / "brief_prompts.toml"
BRIEF_SUFFIX = ".brief.md"
ENGINES = ("local", "claude")

# Token budget. Words become tokens at roughly 4 characters per token in
# English; 3 is deliberately cautious (other languages, names, numbers).
CHARS_PER_TOKEN = 3.0
NOTES_TOKENS = 1200      # longest notes for one part
BRIEF_TOKENS = 2500      # longest brief (LOCAL); Claude gets more room
SAFETY_TOKENS = 512
OVERLAP_SHARE = 0.08     # each part repeats ~8% of the previous one
NEW_LINE_GAP = 1.5       # a pause this long starts a new transcript line (often a new speaker)
MAX_LINE_SECONDS = 45.0


def brief_path(out_dir: Path, source: Path) -> Path:
    return out_dir / (source.name + BRIEF_SUFFIX)


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN) + 1


def stamp(seconds: float) -> str:
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---------------------------------------------------------------- transcript

@dataclass
class Transcript:
    name: str
    duration: Optional[float]
    language: Optional[str]
    lines: list[tuple[float, str]] = field(default_factory=list)  # (start seconds, text)

    def render(self, first: int = 0, last: Optional[int] = None) -> str:
        return "\n".join(f"[{stamp(t)}] {text}" for t, text in self.lines[first:last])


def group_lines(segments: list[dict]) -> list[tuple[float, str]]:
    """Join Whisper's short segments into lines; a pause starts a new line."""
    lines: list[tuple[float, str]] = []
    start, words, end = None, [], 0.0
    for seg in segments:
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        s, e = float(seg.get("start", 0)), float(seg.get("end", 0))
        if start is not None and (s - end >= NEW_LINE_GAP or s - start >= MAX_LINE_SECONDS):
            lines.append((start, " ".join(words)))
            start, words = None, []
        if start is None:
            start = s
        words.append(text)
        end = max(end, e)
    if start is not None:
        lines.append((start, " ".join(words)))
    return lines


def load_transcript(json_path: Path) -> Transcript:
    try:
        data = json.loads(long_path(Path(json_path)).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BriefError(f"Can't read the transcript {Path(json_path).name}: {exc}") from exc
    source = data.get("source") or {}
    name = source.get("name") or Path(json_path).name.removesuffix(".json")
    return Transcript(name=name, duration=source.get("duration_seconds"), language=data.get("language"),
                      lines=group_lines(data.get("segments") or []))


# ---------------------------------------------------------------- templates

def load_templates(path: Optional[Path] = None) -> dict:
    path = Path(path or TEMPLATES)
    try:
        import tomllib
    except ImportError:  # Python 3.10
        import tomli as tomllib
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError as exc:
        raise BriefError(f"{path.name} is missing. Run the update to get it back.") from exc
    except Exception as exc:
        raise BriefError(f"{path.name} has a typo: {exc}") from exc
    shared = data.get("shared") or {}
    for key in ("rules", "format", "chunk", "combine"):
        if not str(shared.get(key, "")).strip():
            raise BriefError(f"{path.name} is missing [shared] {key}.")
    if not data.get("types"):
        raise BriefError(f"{path.name} has no brief types.")
    return data


def brief_types(templates: Optional[dict] = None) -> list[dict]:
    try:
        templates = templates or load_templates()
    except BriefError:
        return [{"id": "general", "label": "General"}]
    return [{"id": k, "label": str(v.get("label") or k)} for k, v in templates["types"].items()]


def clean_name(name: str) -> str:
    return re.sub(r"[\r\n{}<>`*#]", " ", str(name or "")).strip()[:60]


def fill(text: str, values: dict) -> str:
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text.strip()


# ---------------------------------------------------------------- chunking

def chunk_ranges(token_counts: list[int], budget: int, overlap: int) -> list[tuple[int, int]]:
    """Split lines into parts of at most `budget` tokens; each part starts with
    about `overlap` tokens from the end of the previous one. Returns
    (first, last-exclusive) line indexes. Every line is in at least one part."""
    if budget <= 0:
        raise ValueError("budget must be positive")
    ranges: list[tuple[int, int]] = []
    n, first = len(token_counts), 0
    while first < n:
        last, used = first, 0
        while last < n and (used + token_counts[last] <= budget or last == first):
            used += token_counts[last]
            last += 1
        ranges.append((first, last))
        if last >= n:
            break
        # Step back over ~overlap tokens, but always move forward.
        back, nxt = 0, last
        while nxt - 1 > first + 1 and back + token_counts[nxt - 1] <= overlap:
            nxt -= 1
            back += token_counts[nxt]
        first = nxt
    return ranges


def split_long_lines(lines: list[tuple[float, str]], max_tokens: int) -> list[tuple[float, str]]:
    """A single line bigger than a whole part (rare) is cut at word boundaries."""
    out: list[tuple[float, str]] = []
    limit = max(int(max_tokens * CHARS_PER_TOKEN), 40)
    for t, text in lines:
        while len(text) > limit:
            cut = text.rfind(" ", 0, limit)
            cut = cut if cut > limit // 2 else limit
            out.append((t, text[:cut].strip()))
            text = text[cut:].strip()
        out.append((t, text))
    return out


# ---------------------------------------------------------------- making a brief

Progress = Callable[[dict], None]


@dataclass
class BriefOptions:
    brief_type: str = "general"
    your_name: str = ""
    followup: bool = False
    today: Optional[str] = None


def _values(t: Transcript, opts: BriefOptions, templates: dict) -> dict:
    name = clean_name(opts.your_name)
    shared = templates["shared"]
    btype = templates["types"].get(opts.brief_type) or templates["types"].get("general") \
        or next(iter(templates["types"].values()))
    return {
        "your_name": (f"The user (who recorded this and will read the brief) is {name}. "
                      f"Use the name {name} for them, and put their next steps first.")
        if name else ("The user's name is unknown. Call the person who seems to have "
                      "recorded this \"You\", and put their next steps first."),
        "your_label": name or "You",
        "file_name": t.name,
        "duration": human_duration(t.duration),
        "date": opts.today or datetime.now().strftime("%b %d, %Y"),
        "focus": str(btype.get("focus", "")),
        "followup": str(shared.get("followup", "")) if opts.followup else "",
        "_label": str(btype.get("label", opts.brief_type)),
    }


def _header(t: Transcript, values: dict) -> str:
    return (f"Recording: {t.name}\nLength: {values['duration']}\n"
            f"Language: {t.language or 'unknown'}\n")


def make_brief(transcript: Transcript, engine, opts: BriefOptions, on_progress: Optional[Progress] = None,
               stop: Optional[threading.Event] = None, templates: Optional[dict] = None) -> str:
    """Return the brief as Markdown. Reads every line of the transcript."""
    templates = templates or load_templates()
    stop = stop or threading.Event()
    report = on_progress or (lambda info: None)
    if not transcript.lines:
        raise BriefError("This transcript has no speech, so there is nothing to brief.")
    shrink = 1.0
    for _attempt in range(4):
        try:
            return _make(transcript, engine, opts, templates, report, stop, shrink)
        except ContextOverflow:
            shrink *= 0.65  # our token estimate was too low for this text: use smaller parts
            report({"label": "A part was too long for the model — retrying with smaller parts", "fraction": 0.0})
    raise BriefError("The transcript couldn't be fitted into the local model. Try CLAUDE, "
                     "or a model with a longer context.")


def _make(t: Transcript, engine, opts: BriefOptions, templates: dict, report: Progress,
          stop: threading.Event, shrink: float) -> str:
    shared = templates["shared"]
    values = _values(t, opts, templates)
    rules = fill(shared["rules"], values) + "\n\n" + fill(values["focus"], values)
    brief_system = rules + "\n\nFormat:\n" + fill(shared["format"], values)
    brief_out = BRIEF_TOKENS if not engine.online else 16000
    header = _header(t, values)

    def budget_for(system: str, out_tokens: int) -> int:
        room = engine.context_tokens - estimate_tokens(system) - estimate_tokens(header) - out_tokens - SAFETY_TOKENS
        return int(room * shrink)

    lines = t.lines
    whole = t.render()
    one_pass_budget = budget_for(brief_system, brief_out)
    meta_parts = 1

    if estimate_tokens(whole) <= one_pass_budget:
        steps = 1
        report({"step": 1, "steps": 1, "label": "Reading the whole transcript", "fraction": 0.0})
        text = _ask(engine, brief_system, header + "\nTranscript:\n" + whole, brief_out,
                    report, stop, 1, 1, "Writing the brief", preview=True)
    else:
        chunk_system = rules + "\n\n" + fill(shared["chunk"], {**values, "part": "N", "parts": "N", "range": "…"})
        part_budget = budget_for(chunk_system, NOTES_TOKENS)
        if part_budget < 300:
            raise BriefError("The model's context is too small to read this transcript.")
        lines = split_long_lines(lines, part_budget)
        work = Transcript(t.name, t.duration, t.language, lines)
        counts = [estimate_tokens(f"[{stamp(s)}] {x}") + 1 for s, x in lines]
        ranges = chunk_ranges(counts, part_budget, int(part_budget * OVERLAP_SHARE))
        meta_parts = len(ranges)
        steps = len(ranges) + 1
        notes: list[str] = []
        for i, (a, b) in enumerate(ranges, 1):
            span = f"{stamp(lines[a][0])}–{stamp(lines[b - 1][0])}"
            system = rules + "\n\n" + fill(shared["chunk"], {**values, "part": i, "parts": len(ranges), "range": span})
            note = _ask(engine, system, header + f"\nTranscript part {i} of {len(ranges)}:\n" + work.render(a, b),
                        NOTES_TOKENS, report, stop, i, steps, f"Reading part {i} of {len(ranges)} ({span})")
            notes.append(f"### Part {i} of {len(ranges)} ({span})\n{note}")

        # Combine. If all notes don't fit at once, merge them in groups first.
        combine_budget = budget_for(brief_system + shared["combine"], brief_out)
        round_no = 0
        while estimate_tokens("\n\n".join(notes)) > combine_budget and len(notes) > 1:
            round_no += 1
            merge_system = (rules + "\n\n" + fill(shared["combine"], {**values, "parts": "several"})
                            + "\n\nThis is an in-between step: write merged NOTES with the same headings "
                              "as the notes (not the brief). Keep every name, number, date and promise.")
            merge_budget = budget_for(merge_system, NOTES_TOKENS)
            groups, current = [], []
            for note in notes:
                if current and estimate_tokens("\n\n".join(current + [note])) > merge_budget:
                    groups.append(current)
                    current = []
                current.append(note)
            groups.append(current)
            if len(groups) == len(notes):  # each note alone is too big to merge: stop trying
                break
            steps += len(groups)
            merged = []
            for g, group in enumerate(groups, 1):
                merged.append(_ask(engine, merge_system, header + "\nNotes:\n" + "\n\n".join(group), NOTES_TOKENS,
                                   report, stop, steps - len(groups) + g - 1, steps,
                                   f"Combining notes (round {round_no}, group {g} of {len(groups)})"))
            notes = [f"### Notes group {k}\n{m}" for k, m in enumerate(merged, 1)]
        system = brief_system + "\n\n" + fill(shared["combine"], {**values, "parts": meta_parts})
        text = _ask(engine, system, header + "\nNotes:\n" + "\n\n".join(notes), brief_out,
                    report, stop, steps, steps, "Writing the brief", preview=True)

    return _finish(text, t, values, engine, meta_parts)


def _ask(engine, system: str, user: str, max_tokens: int, report: Progress, stop: threading.Event,
         step: int, steps: int, label: str, preview: bool = False) -> str:
    if stop.is_set():
        raise BriefError("Stopped.")
    produced = {"chars": 0, "text": ""}
    expected = max_tokens * CHARS_PER_TOKEN * 0.5  # a typical answer is about half the limit

    def on_text(piece: str) -> None:
        if piece == "\x00reset":
            produced.update(chars=0, text="")
            return
        produced["chars"] += len(piece)
        if preview:
            produced["text"] += piece
        report({"step": step, "steps": steps, "label": label,
                "fraction": min(produced["chars"] / expected, 0.95),
                **({"preview": produced["text"]} if preview else {})})

    report({"step": step, "steps": steps, "label": label, "fraction": 0.0})
    return engine.complete(system, user, max_tokens, on_text, stop)


def _finish(text: str, t: Transcript, values: dict, engine, parts: int) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", text).strip()  # some models wrap it in a code block
    engine_label = ("CLAUDE (" + getattr(engine, "model", "") + ")") if engine.online \
        else f"LOCAL ({getattr(getattr(engine, 'model', None), 'name', 'local')})"
    meta = (f"_{values['duration']} · {values['_label']} · {engine_label} · made {values['date']}"
            + (f" · read in {parts} overlapping parts" if parts > 1 else "")
            + " · AI-written: check names, numbers and dates against the transcript._")
    title = f"# Brief — {t.name}"
    if text.startswith("# "):
        first, _, rest = text.partition("\n")
        return f"{first}\n\n{meta}\n\n{rest.strip()}\n"
    return f"{title}\n\n{meta}\n\n{text}\n"


def write_brief(out_dir: Path, source_name: str, text: str) -> Path:
    path = Path(out_dir) / (source_name + BRIEF_SUFFIX)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    _write_text(path, text)  # atomic: "<name>.partial" first, then renamed
    return path


# ---------------------------------------------------------------- engines

def make_engine(kind: str, local_model: str = "", api_key: Optional[str] = None, check: bool = True):
    if kind == "claude":
        if api_key is None:
            from .appdata import load_key
            api_key = load_key()
        return ClaudeEngine(api_key)
    if kind != "local":
        raise BriefError(f"Unknown engine '{kind}'. Use local or claude.")
    model = choose_local_model(detect_memory(), local_model)
    if check:
        if not start_ollama():
            raise BriefError("LOCAL isn't set up yet. Run the 'Set up local AI' step "
                             "(see Help › Brief), or choose CLAUDE.")
        if not has_model(model.name):
            raise BriefError(f"The local model {model.name} isn't downloaded yet "
                             f"(about {model.size_gb:g} GB). Click SET UP LOCAL AI on the BRIEF tab.")
    return OllamaEngine(model)


def local_status(local_model: str = "", start: bool = False) -> dict:
    memory = detect_memory()
    model = choose_local_model(memory, local_model)
    from .brief_engines import find_ollama
    version = ollama_version()
    if not version and start and start_ollama():
        version = ollama_version()
    models = installed_models() if version else []
    path = find_ollama()
    return {
        "installed": bool(version or path),
        "path": path or "",
        "models": models,
        "running": bool(version),
        "version": version or "",
        "memory": memory["text"],
        "model": model.name,
        "model_label": model.label,
        "model_size_gb": model.size_gb,
        "context": model.context,
        "model_ready": bool(version) and has_model(model.name, models),
    }


# ---------------------------------------------------------------- command line

def brief_file(json_path: Path, engine, opts: BriefOptions, out_dir: Optional[Path] = None,
               verbose: bool = True) -> Path:
    t = load_transcript(json_path)
    last = {"label": ""}

    def progress(info: dict) -> None:
        if verbose and info.get("label") and info["label"] != last["label"]:
            last["label"] = info["label"]
            print(f"   · {info['label']}…", flush=True)

    text = make_brief(t, engine, opts, progress)
    return write_brief(out_dir or Path(json_path).parent, t.name, text)


def brief_after_run(path: Path, recursive: bool, out: Optional[Path], engine_kind: str,
                    brief_type: str, cfg: dict) -> int:
    """transcribe.py --brief: a brief for every finished transcript in the batch
    that doesn't have one yet. One failed brief never stops the others."""
    from .media import MediaError, scan
    from .writers import done_marker
    try:
        sources = scan(path, recursive)
    except MediaError as exc:
        print(f"✗ Brief: {exc}")
        return 1
    todo = []
    for source in sources:
        out_dir = Path(out).expanduser() if out else source.parent
        if done_marker(out_dir, source).exists() and not long_path(brief_path(out_dir, source)).exists():
            todo.append((source, out_dir))
    if not todo:
        print("\nBriefs: nothing new to brief.")
        return 0
    print(f"\nBriefs ({engine_kind.upper()}) for {len(todo)} file(s)")
    try:
        engine = make_engine(engine_kind, str(cfg.get("brief_local_model") or ""))
    except BriefError as exc:
        print(f"✗ {exc}")
        return 1
    if engine.online:
        print("ⓘ CLAUDE sends the transcript TEXT (never the audio) to Anthropic over the internet.")
    opts = BriefOptions(brief_type=brief_type, your_name=str(cfg.get("your_name") or ""))
    code = 0
    for source, out_dir in todo:
        print(f"{source.name}")
        try:
            print(f"   ✓ {brief_file(done_marker(out_dir, source), engine, opts, out_dir)}")
        except BriefError as exc:
            print(f"   ✗ {exc}")
            code = 1
    return code


def setup_local(assume_yes: bool = False) -> int:
    print("AV Transcriber — set up local AI for briefs\n")
    status = local_status(start=True)
    print(f"  Computer: {status['memory']}")
    print(f"  Model:    {status['model']} ({status['model_label']}, reads ~{status['context']:,} tokens at once)")
    if not status["running"]:
        print("\n  ✗ Ollama isn't installed or isn't running. The setup_local_ai script installs it.")
        return 1
    print(f"  Ollama:   {status['version']} (running)")
    if status["model_ready"]:
        print("\n  ✓ The model is already downloaded. LOCAL briefs work offline.")
        return 0
    print(f"\n  The model is a one-time download of about {status['model_size_gb']:g} GB."
          "\n  It needs internet once; after that, briefs work fully offline.")
    if not assume_yes:
        answer = input("  Download it now? Type Y and press Enter: ").strip().lower()
        if answer not in ("y", "yes"):
            print("  Skipped. You can run this again any time.")
            return 0
    last = {"pct": -1}

    def progress(fraction: float, status_text: str) -> None:
        pct = int(fraction * 100)
        if pct != last["pct"]:
            last["pct"] = pct
            print(f"\r  Downloading… {pct:3d}%  {status_text[:40]:<40}", end="", flush=True)

    try:
        pull_model(status["model"], progress, threading.Event())
    except BriefError as exc:
        print(f"\n  ✗ {exc}")
        return 1
    print("\n  ✓ Done. LOCAL briefs now work offline.")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(prog="python -m avtool.brief", description="Make a brief from a finished transcript.")
    p.add_argument("files", nargs="*", help="finished transcripts (<name>.json, written next to each recording)")
    p.add_argument("--engine", choices=ENGINES, default="local")
    p.add_argument("--type", dest="brief_type", default=None, help="client, mentoring or general")
    p.add_argument("--name", default=None, help="your name, so the brief knows which speaker is you")
    p.add_argument("--followup", action="store_true", help="also draft a short follow-up message")
    p.add_argument("--setup", action="store_true", help="set up LOCAL: download the local model once")
    p.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--status", action="store_true", help="show what is ready")
    p.add_argument("--ready", action="store_true", help=argparse.SUPPRESS)  # setup scripts: is LOCAL ready?
    args = p.parse_args(argv)
    if args.setup:
        return setup_local(args.yes)
    if args.ready:  # exit code 0 = LOCAL briefs are ready; prints the plan for this computer
        s = local_status(start=True)
        print(f"{s['model']} (about {s['model_size_gb']:g} GB, one time) for {s['memory']}")
        return 0 if s["model_ready"] else 1
    from .cli import DEFAULT_CONFIG, load_config
    cfg = load_config(DEFAULT_CONFIG)
    if args.status:
        s = local_status(start=True)
        from .appdata import load_key
        print(f"LOCAL:  {'ready' if s['model_ready'] else 'not set up'} · {s['model']} · {s['memory']}")
        print(f"        Ollama program: {s['path'] or 'not found'}")
        print(f"        Ollama running: {('yes, version ' + s['version']) if s['running'] else 'no'}")
        print(f"        Models downloaded: {', '.join(s['models']) or 'none'}")
        print(f"CLAUDE: {'API key saved' if load_key() else 'no API key saved'}")
        return 0
    if not args.files:
        p.print_help()
        return 2
    opts = BriefOptions(brief_type=args.brief_type or cfg.get("brief_type", "general"),
                        your_name=cfg.get("your_name", "") if args.name is None else args.name,
                        followup=args.followup)
    try:
        engine = make_engine(args.engine, str(cfg.get("brief_local_model") or ""))
    except BriefError as exc:
        print(f"✗ {exc}")
        return 1
    if engine.online:
        print("ⓘ CLAUDE sends the transcript TEXT (never the audio) to Anthropic over the internet.")
    code = 0
    for f in args.files:
        path = Path(f)
        if path.suffix.lower() != ".json":
            path = path.with_name(path.name + ".json")
        print(f"Brief for {path.name}")
        try:
            out = brief_file(path, engine, opts)
            print(f"   ✓ {out}")
        except BriefError as exc:  # one failed file never stops the others
            print(f"   ✗ {exc}")
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
