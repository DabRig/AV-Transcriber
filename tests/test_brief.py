"""Tests for BRIEF (summaries of finished transcripts).

No network and no real AI model: both engines are replaced by stand-ins, or
talk to a tiny fake Ollama server on 127.0.0.1. All transcripts are made up.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from avtool import appdata, brief, brief_engines  # noqa: E402
from avtool.brief import BriefOptions, Transcript, chunk_ranges, make_brief  # noqa: E402
from avtool.brief_engines import BriefError, ContextOverflow  # noqa: E402
from avtool.gui import server as srv  # noqa: E402


# ---------------------------------------------------------------- stand-ins

class FakeEngine:
    """Records every prompt; answers with a tiny brief (or notes)."""

    def __init__(self, kind: str = "local", context: int = 8192):
        self.name = kind
        self.online = kind == "claude"
        self.context_tokens = context
        self.model = "claude-opus-5-5" if self.online else brief_engines.LocalModel("fake:1b", 1, context, "Fake")
        self.calls: list[tuple[str, str]] = []

    def complete(self, system, user, max_tokens, on_text, stop):
        self.calls.append((system, user))
        assert brief.estimate_tokens(system + user) + max_tokens <= self.context_tokens, "prompt too big"
        answer = "# Brief — x\n\n## Summary\nA made-up call.\n\n## Next steps\n### Sam\n- Send the script"
        on_text(answer)
        return answer


def made_up_call(lines: int = 600) -> Transcript:
    """A fictional call (7 s per line): every line carries a unique marker word."""
    return Transcript("Made-up call.m4a", lines * 7.0, "en",
                      [(i * 7.0, f"MARK{i:04d} we talked about the launch plan and the budget for week {i % 9}")
                       for i in range(lines)])


# ---------------------------------------------------------------- chunking

def test_chunks_cover_every_line_and_overlap():
    counts = [17, 3, 40, 22, 9, 31, 12, 5, 28, 19] * 30
    ranges = chunk_ranges(counts, budget=120, overlap=25)
    covered = {i for a, b in ranges for i in range(a, b)}
    assert covered == set(range(len(counts)))
    for (a1, b1), (a2, b2) in zip(ranges, ranges[1:]):
        assert a1 < a2 <= b1          # moves forward, and the next part starts inside this one
        assert b2 > b1
    for a, b in ranges:
        assert sum(counts[a:b]) <= 120 or b - a == 1


def test_long_transcript_is_read_in_full_with_overlap():
    """A transcript much longer than the model's context is split into parts,
    every line reaches the model, and the brief is written from all parts' notes."""
    t = made_up_call(1500)  # ~3 hours: far longer than the context
    engine = FakeEngine(context=8192)
    assert brief.estimate_tokens(t.render()) > 3 * engine.context_tokens
    steps = []
    text = make_brief(t, engine, BriefOptions(your_name="Sam", brief_type="client"), steps.append)

    part_calls = [u for s, u in engine.calls if "Transcript part" in u]
    assert len(part_calls) >= 4
    seen = set()
    for user in part_calls:
        seen |= {int(m) for m in __import__("re").findall(r"MARK(\d{4})", user)}
    assert seen == set(range(1500))                       # nothing was left out
    first, second = part_calls[0], part_calls[1]
    last_of_first = max(int(m) for m in __import__("re").findall(r"MARK(\d{4})", first))
    assert f"MARK{last_of_first:04d}" in second           # parts overlap

    final_system, final_user = engine.calls[-1]
    assert "Notes:" in final_user and f"Part {len(part_calls)} of {len(part_calls)}" in final_user
    assert "Sam" in final_system and "client" in final_system.lower()
    assert text.startswith("# Brief") and "read in" in text and "overlapping parts" in text
    assert any(s.get("label", "").startswith("Reading part") for s in steps)


def test_short_transcript_is_one_pass():
    t = made_up_call(40)
    engine = FakeEngine("claude", context=600_000)
    make_brief(t, engine, BriefOptions(followup=True))
    assert len(engine.calls) == 1
    system, user = engine.calls[0]
    assert all(f"MARK{i:04d}" in user for i in range(40))
    assert "## Follow-up message" in system
    assert '"You"' in system  # no name set: the brief says "You"


def test_context_overflow_retries_with_smaller_parts():
    t = made_up_call(300)

    class Overflowing(FakeEngine):
        def complete(self, system, user, max_tokens, on_text, stop):
            if len(self.calls) == 0:
                self.calls.append((system, user))
                raise ContextOverflow("too long")
            return super().complete(system, user, max_tokens, on_text, stop)

    engine = Overflowing(context=8192)
    assert make_brief(t, engine, BriefOptions()).startswith("# Brief")


def test_templates_have_the_three_brief_types():
    t = brief.load_templates()
    assert {"client", "mentoring", "general"} <= set(t["types"])
    labels = {x["label"] for x in brief.brief_types(t)}
    assert {"Client call", "Conversation / mentoring", "General"} <= labels


def test_write_brief_is_atomic(tmp_path):
    path = brief.write_brief(tmp_path, "call.m4a", "# Brief\n")
    assert path == tmp_path / "call.m4a.brief.md" and path.read_text() == "# Brief\n"
    assert not list(tmp_path.glob("*.partial"))


def test_model_choice_follows_memory():
    pick = brief_engines.choose_local_model
    assert pick({"kind": "nvidia", "gb": 8}).name == "qwen3:8b"
    assert pick({"kind": "nvidia", "gb": 24}).name == "qwen3:30b-a3b"
    assert pick({"kind": "apple", "gb": 16}).name == "qwen3:8b"
    assert pick({"kind": "apple", "gb": 8}).name == "qwen3:4b"
    assert pick({"kind": "apple", "gb": 32}).name == "qwen3:14b"
    assert pick({"kind": "cpu", "gb": 64}).name == "qwen3:4b"
    assert pick({"kind": "apple", "gb": 16}, "llama3.1:8b").context == 8192  # a model we don't know


# ---------------------------------------------------------------- LOCAL engine (fake Ollama)

@pytest.fixture
def fake_ollama(monkeypatch):
    seen: list[dict] = []
    behaviour = {"prompt_eval": 100}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            for piece in ["# Brief — call\n", "## Summary\n", "Made up."]:
                self.wfile.write(json.dumps({"message": {"content": piece}, "done": False}).encode() + b"\n")
            self.wfile.write(json.dumps({"done": True, "done_reason": "stop",
                                         "prompt_eval_count": behaviour["prompt_eval"]}).encode() + b"\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(brief_engines, "OLLAMA_URL", f"http://127.0.0.1:{server.server_address[1]}")
    yield seen, behaviour
    server.shutdown()


def test_ollama_sets_the_context_on_every_request(fake_ollama):
    seen, behaviour = fake_ollama
    engine = brief_engines.OllamaEngine(brief_engines.QWEN3_8B)
    pieces = []
    out = engine.complete("system", "user", 900, pieces.append, threading.Event())
    assert out.startswith("# Brief") and len(pieces) == 3
    assert seen[0]["options"]["num_ctx"] == 16384 and seen[0]["options"]["num_predict"] == 900
    assert seen[0]["think"] is False and seen[0]["stream"] is True

    behaviour["prompt_eval"] = 16384  # the prompt filled the whole context: something was cut
    with pytest.raises(ContextOverflow):
        engine.complete("system", "user", 900, pieces.append, threading.Event())


def test_ollama_not_running_is_explained(monkeypatch):
    monkeypatch.setattr(brief_engines, "OLLAMA_URL", "http://127.0.0.1:9")  # nothing listens there
    engine = brief_engines.OllamaEngine(brief_engines.QWEN3_4B)
    with pytest.raises(BriefError, match="isn't running"):
        engine.complete("s", "u", 10, lambda x: None, threading.Event())


# ---------------------------------------------------------------- CLAUDE engine (fake client)

class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeStream:
    def __init__(self, events, final):
        self.events, self.final = events, final

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(self.events)

    def get_final_message(self):
        return self.final


class FakeClient:
    def __init__(self, events=(), final=None, error=None):
        self.kwargs = None
        outer = self

        class Messages:
            def stream(self, **kwargs):
                outer.kwargs = kwargs
                if error:
                    raise error
                return FakeStream(list(events), final)

        self.beta = _Obj(messages=Messages())


def _text_event(text):
    return _Obj(type="content_block_delta", delta=_Obj(type="text_delta", text=text))


def test_claude_streams_and_uses_the_default_model():
    final = _Obj(stop_reason="end_turn", content=[_Obj(type="text", text="# Brief — call\n\nDone.")])
    client = FakeClient([_text_event("# Brief"), _text_event(" — call")], final)
    engine = brief_engines.ClaudeEngine(None, client=client)
    seen = []
    assert engine.complete("sys", "the transcript", 4000, seen.append, threading.Event()).startswith("# Brief")
    assert seen == ["# Brief", " — call"]
    assert client.kwargs["model"] == "claude-opus-5-5"
    assert client.kwargs["messages"][0]["content"] == "the transcript"


def test_claude_refusal_and_errors_are_plain_language():
    import anthropic
    import httpx2
    refused = _Obj(stop_reason="refusal", content=[])
    with pytest.raises(BriefError, match="declined"):
        brief_engines.ClaudeEngine(None, client=FakeClient([], refused)).complete("s", "u", 10, print, threading.Event())

    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    cases = {
        "API key": anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=req), body=None),
        "too many": anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=req), body=None),
        "internet": anthropic.APIConnectionError(request=req),
    }
    for words, error in cases.items():
        with pytest.raises(BriefError, match=words):
            brief_engines.ClaudeEngine(None, client=FakeClient(error=error)).complete("s", "u", 10, print,
                                                                                     threading.Event())
    with pytest.raises(BriefError, match="API key"):
        brief_engines.ClaudeEngine(None)  # no key saved


# ---------------------------------------------------------------- API key storage

@pytest.fixture
def data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return tmp_path


def test_key_is_stored_outside_the_project_folder(data_home, monkeypatch):
    key = "sk-ant-api03-" + "x" * 40 + "WXYZ"
    appdata.save_key(key)
    path = appdata.key_path()
    assert appdata.PROJECT_DIR not in path.resolve().parents
    assert data_home in path.resolve().parents
    assert appdata.load_key() == key and appdata.key_hint() == "…WXYZ"
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(ValueError):
        appdata.save_key("not-a-key")
    appdata.delete_key()
    assert appdata.load_key() is None
    assert not list(ROOT.rglob(appdata.KEY_FILE))  # never inside the project

    monkeypatch.setattr(appdata.sys, "platform", "win32")
    assert appdata.app_data_dir() == data_home / "local" / "AV Transcriber"
    monkeypatch.setattr(appdata.sys, "platform", "darwin")
    assert appdata.app_data_dir() == data_home / "home" / "Library" / "Application Support" / "AV Transcriber"


# ---------------------------------------------------------------- the app's routes

@pytest.fixture(scope="module")
def clip(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("clips")
    subprocess.run([sys.executable, str(ROOT / "samples" / "make_samples.py"), "--out", str(out)],
                   check=True, capture_output=True)
    return out / "sample.wav"


@pytest.fixture
def app(tmp_path, clip, monkeypatch, data_home):
    monkeypatch.setattr(srv, "GUI_SETTINGS", tmp_path / "gui_settings.json")
    folder = tmp_path / "recordings"
    folder.mkdir()
    shutil.copy(clip, folder / "Made-up call.wav")
    state = srv.AppState(backend_choice="test", temp_root=tmp_path / "temp")
    state.settings["keep_awake"] = False
    engines = []

    def factory(kind, model=""):
        engines.append(FakeEngine(kind, 8192 if kind == "local" else 600_000))
        return engines[-1]

    state.briefs.engine_factory = factory
    server, url = srv.start_server(state)
    base, token = url.split("/#t=")
    yield {"state": state, "base": base, "token": token, "folder": folder, "engines": engines}
    server.shutdown()


def call(app, path, body=None, token=None, host=None):
    req = urllib.request.Request(app["base"] + path, data=None if body is None else json.dumps(body).encode())
    req.add_header("X-AVTool-Token", app["token"] if token is None else token)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if host:
        req.add_header("Host", host)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def wait_until(app, condition, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        s = call(app, "/api/state")
        if condition(s):
            return s
        time.sleep(0.1)
    raise AssertionError("timed out")


def transcribe(app):
    call(app, "/api/add", {"paths": [str(app["folder"])]})
    wait_until(app, lambda s: s["items"] and s["items"][0]["status"] == "ready")
    call(app, "/api/start", {})
    return wait_until(app, lambda s: not s["running"] and s["items"][0]["status"] == "done")["items"][0]


def test_brief_routes_are_locked_down(app):
    for path, body in [("/api/brief?id=x", None), ("/api/brief/start", {"id": "x"}),
                       ("/api/brief/key", {"key": ""}), ("/api/brief/pull", {})]:
        with pytest.raises(urllib.error.HTTPError) as e:
            call(app, path, body, token="wrong")
        assert e.value.code == 403
        with pytest.raises(urllib.error.HTTPError) as e:  # DNS rebinding
            call(app, path, body, host="evil.example:80")
        assert e.value.code == 403


def test_make_a_local_brief(app, tmp_path):
    item = transcribe(app)
    assert call(app, "/api/state")["network"] == "local"
    r = call(app, "/api/brief/start", {"id": item["id"], "engine": "local"})
    assert r["ok"] is True
    s = wait_until(app, lambda s: s["brief"]["job"] is None and s["brief"]["last"])
    assert s["brief"]["last"]["ok"] is True
    out = app["folder"] / "Made-up call.wav.brief.md"
    assert out.exists() and out.read_text().startswith("# Brief")
    assert not list(app["folder"].glob("*.partial"))
    b = call(app, f"/api/brief?id={item['id']}")
    assert b["exists"] and b["path"] == str(out) and "Summary" in b["text"]
    assert app["state"].allowed_path(str(out))
    assert [i for i in s["items"] if i["id"] == item["id"]][0]["has_brief"] is True


def test_claude_needs_confirmation_and_shows_online(app, monkeypatch):
    item = transcribe(app)
    with pytest.raises(urllib.error.HTTPError) as e:   # must confirm the "sends text to Anthropic" notice
        call(app, "/api/brief/start", {"id": item["id"], "engine": "claude"})
    assert e.value.code == 409

    gate = threading.Event()
    original = FakeEngine.complete

    def slow(self, *a, **kw):
        gate.wait(10)
        return original(self, *a, **kw)

    monkeypatch.setattr(FakeEngine, "complete", slow)
    assert call(app, "/api/brief/start", {"id": item["id"], "engine": "claude", "confirm_online": True})["ok"]
    s = wait_until(app, lambda s: s["brief"]["job"] and s["brief"]["job"]["state"] == "running")
    assert s["network"] == "online"            # the header honestly says ONLINE
    gate.set()
    s = wait_until(app, lambda s: s["brief"]["job"] is None)
    assert s["network"] == "local" and s["brief"]["last"]["ok"]


def test_key_route_never_returns_the_key(app):
    key = "sk-ant-api03-" + "k" * 40 + "9876"
    r = call(app, "/api/brief/key", {"key": key})
    assert r == {"has_key": True, "hint": "…9876"}
    state = call(app, "/api/state")
    assert key not in json.dumps(state, ensure_ascii=False)
    assert state["brief"]["claude"] == {"has_key": True, "hint": "…9876"}
    with pytest.raises(urllib.error.HTTPError) as e:
        call(app, "/api/brief/key", {"key": "hello"})
    assert e.value.code == 400
    assert call(app, "/api/brief/key", {"key": ""})["has_key"] is False


def test_brief_follows_custom_output_folder_and_auto_setting(app, tmp_path):
    out = tmp_path / "Transcripts"
    out.mkdir()
    call(app, "/api/settings", {"out": str(out), "brief_after": True, "your_name": "Sam\n{x}",
                                "brief_type": "mentoring", "brief_engine": "nope"})
    s = call(app, "/api/state")["settings"]
    assert s["your_name"] == "Sam  x" and s["brief_type"] == "mentoring" and s["brief_engine"] == "local"
    transcribe(app)  # "Make a brief after transcribing" queues it by itself
    wait_until(app, lambda s: s["brief"]["last"] is not None and s["brief"]["job"] is None)
    assert (out / "Made-up call.wav.brief.md").exists()
    assert not (app["folder"] / "Made-up call.wav.brief.md").exists()
    system = app["engines"][-1].calls[0][0]
    assert "Sam" in system and "mentoring" in system.lower()


def test_one_failed_brief_does_not_stop_the_next(app):
    item = transcribe(app)

    def broken(kind, model=""):
        raise BriefError("The local AI isn't set up.")

    app["state"].briefs.engine_factory = broken
    call(app, "/api/brief/start", {"id": item["id"], "engine": "local"})
    s = wait_until(app, lambda s: s["brief"]["last"] and s["brief"]["job"] is None)
    assert s["brief"]["last"]["ok"] is False and "isn't set up" in s["brief"]["last"]["error"]
    assert any("✗ Brief" in line["text"] for line in s["log"])


# ---------------------------------------------------------------- the page

def test_brief_tab_exists():
    html = (ROOT / "avtool" / "gui" / "static" / "index.html").read_text()
    js = (ROOT / "avtool" / "gui" / "static" / "app.js").read_text()
    assert 'data-tab="brief"' in html and 'id="tab-brief"' in html
    for needed in ('id="brief-engine"', 'data-value="local"', 'data-value="claude"', 'id="btn-brief-make"',
                   'id="btn-brief-open"', 'id="btn-brief-copy"', 'id="btn-brief-reveal"', 'id="brief-confirm"',
                   'id="net-label"', 'data-title="Brief"'):
        assert needed in html, needed
    assert "never leave this computer" in html  # the online notice
    assert "/api/brief/start" in js and "confirm_online" in js
    # Briefs are shown with textContent only: model output can't become page code.
    render = js[js.index("function renderMarkdown"):js.index("let briefSel")]
    assert "innerHTML = \"\"" in render and "innerHTML +=" not in render


def test_scripts_keep_personal_files_and_windows_line_endings():
    mac = (ROOT / "update.command").read_text()
    win = (ROOT / "update_windows.ps1").read_text()
    for name in ("glossary.txt", "config.toml", "brief_prompts.toml"):
        assert f'--exclude "{name}"' in mac and name in win.split("/XF", 1)[1]
    for bat in ROOT.glob("*.bat"):
        raw = bat.read_bytes()
        assert raw.count(b"\r\n") == raw.count(b"\n"), bat.name  # CRLF on every line
    # The normal setup only OFFERS local AI: nothing large downloads without a "Y".
    win_setup = (ROOT / "setup_windows.ps1").read_text()
    mac_setup = (ROOT / "setup_mac.command").read_text()
    assert "winget install --id Ollama" not in win_setup and "brew install ollama" not in mac_setup
    assert 'if ($answer -match "^[Yy]")' in win_setup and '"$ANSWER" =~ ^[Yy]' in mac_setup


def test_panel_split_setting(app):
    assert call(app, "/api/state")["settings"]["split"] == 0.5           # 50 / 50 by default
    assert call(app, "/api/settings", {"split": 0.66})["split"] == 0.66
    assert call(app, "/api/settings", {"split": 5})["split"] == 0.8      # kept within 20–80 %
    assert call(app, "/api/settings", {"split": "wide"})["split"] == 0.8
    html = (ROOT / "avtool" / "gui" / "static" / "index.html").read_text()
    assert 'id="splitter"' in html and 'role="separator"' in html
    assert html.index('class="rack') < html.index('id="splitter"') < html.index('class="side')


def test_finds_ollama_and_vram_on_windows_without_path(monkeypatch, tmp_path):
    """V2.2.0 on a PC: an app opened before Ollama was installed didn't see it,
    and a PC whose nvidia-smi couldn't be found got the smallest model."""
    exe = tmp_path / "Program Files" / "Ollama" / "ollama.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    monkeypatch.setattr(brief_engines.shutil, "which", lambda name: None)
    monkeypatch.setattr(brief_engines.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setenv("WINDIR", str(tmp_path / "Windows"))
    monkeypatch.setattr(brief_engines, "_windows_path_dirs", lambda: [])
    assert brief_engines.find_ollama() == str(exe)

    monkeypatch.setattr(brief_engines, "_nvidia_vram_registry_gb", lambda: 12.0)
    assert brief_engines._nvidia_vram_gb() == 12.0                  # no nvidia-smi: the registry answers
    assert brief_engines.choose_local_model({"kind": "nvidia", "gb": 12.0}).name == "qwen3:8b"


def test_pace_moves_while_reading_and_learns_the_speed(data_home):
    """V2.2.4: the BRIEF bar sat still while a local model read the transcript
    (no words yet). Progress and TIME LEFT now come from the clock and the
    computer's measured speed, remembered for the next brief."""
    from avtool.brief_pace import Pace, load_speeds
    clock = [100.0]

    class Engine:
        online = False
        speed_key = "local:qwen3:4b"
        last_stats = None

    engine = Engine()
    pace = Pace(engine, clock=lambda: clock[0])
    pace.set_plan([(3000, 500), (3000, 500), (1500, 900)])
    pace.start_step(0, 3000)
    first = pace.now()
    assert first["estimating"] and first["eta"] is None            # first brief: no guess yet
    clock[0] += 10
    reading = pace.now()
    assert reading["overall"] > first["overall"] and reading["phase"] == "reading"  # moves with no words

    pace.on_text("x" * 300)                                         # words start
    clock[0] += 5
    pace.on_text("y" * 300)
    writing = pace.now()
    assert writing["phase"] == "writing" and writing["eta"] > 0
    engine.last_stats = {"read_tokens": 3000, "read_seconds": 10, "write_tokens": 500, "write_seconds": 20}
    pace.end_step()
    saved = load_speeds("local:qwen3:4b")
    assert saved and saved["write"] == 25.0                        # 500 tokens in 20 s

    later = Pace(engine, clock=lambda: clock[0])                    # the next brief knows the speed
    later.set_plan([(3000, 500)])
    later.start_step(0, 3000)
    assert not later.now()["estimating"] and later.now()["eta"] > 0


def test_brief_job_reports_progress_and_time_left(app, monkeypatch):
    item = transcribe(app)
    gate = threading.Event()
    original = FakeEngine.complete

    def slow(self, *a, **kw):
        gate.wait(10)
        return original(self, *a, **kw)

    monkeypatch.setattr(FakeEngine, "complete", slow)
    call(app, "/api/brief/start", {"id": item["id"], "engine": "local"})
    job = wait_until(app, lambda s: s["brief"]["job"] and s["brief"]["job"]["state"] == "running"
                     and "overall" in s["brief"]["job"])["brief"]["job"]
    assert {"overall", "eta", "elapsed", "phase", "estimating"} <= set(job)
    assert job["label"].startswith("Reading")
    gate.set()
    wait_until(app, lambda s: s["brief"]["job"] is None)
