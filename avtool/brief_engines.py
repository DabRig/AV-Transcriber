"""The two engines that write a brief: LOCAL (Ollama, offline) and CLAUDE (online).

Both offer one call, `complete(system, user, max_tokens, on_text, stop)`, which
returns the model's answer as text and reports the text as it streams in.

LOCAL — Ollama on this computer (http://127.0.0.1:11434)
    Why Ollama: one install command on both systems (winget on Windows, brew on
    a Mac), it uses the Apple GPU (Metal/MLX) and NVIDIA GPUs (CUDA) by itself,
    it runs in the background as a small local server with a plain HTTP API,
    and models download with one command. LM Studio is similar but is a desktop
    app first; llama.cpp and MLX-LM alone need more setup per computer.

    The context length (num_ctx) is set on EVERY request. Ollama otherwise
    uses a small default and silently drops the start of a long prompt. The
    model is chosen by memory: graphics memory (VRAM) on an NVIDIA PC, unified
    memory on a Mac. See MODEL_TIERS.

CLAUDE — Anthropic's Claude API (needs internet and an API key)
    Uses the official `anthropic` SDK with streaming. The key is read from the
    per-user app data folder (avtool/appdata.py). Only the transcript TEXT is
    sent, never audio.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

OLLAMA_URL = "http://127.0.0.1:11434"  # loopback only: LOCAL never leaves this computer
CLAUDE_MODEL = "claude-opus-5-5"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

OnText = Callable[[str], None]


class BriefError(Exception):
    """A problem explained in plain language, ready to show to the user."""


class ContextOverflow(BriefError):
    """The prompt filled the model's whole context, so some of it was cut off."""


# ---------------------------------------------------------------- choosing a local model

@dataclass(frozen=True)
class LocalModel:
    name: str        # Ollama tag
    size_gb: float   # download size
    context: int     # num_ctx we ask for on every request
    label: str       # plain-language description


# Qwen3 (Alibaba, Apache-2.0): strong at following a fixed format, good in
# English and Spanish, and reads up to 40,960 tokens. With "think" turned off it
# answers directly. Sizes are Ollama's default 4-bit downloads. The context is
# what fits next to the model in memory (the model's working memory grows
# with the context: roughly 0.1–0.16 MB per token for these models).
QWEN3_4B = LocalModel("qwen3:4b", 2.5, 8192, "Qwen3 4B · light")
QWEN3_8B_SHORT = LocalModel("qwen3:8b", 5.2, 12288, "Qwen3 8B · balanced")
QWEN3_8B = LocalModel("qwen3:8b", 5.2, 16384, "Qwen3 8B · balanced")
QWEN3_8B_LONG = LocalModel("qwen3:8b", 5.2, 24576, "Qwen3 8B · balanced")
QWEN3_14B = LocalModel("qwen3:14b", 9.3, 24576, "Qwen3 14B · detailed")
QWEN3_30B = LocalModel("qwen3:30b-a3b", 19.0, 32768, "Qwen3 30B-A3B · best local")

# (minimum memory in GB, model). The first row that fits wins.
MODEL_TIERS = {
    # NVIDIA: graphics memory (VRAM). The model and its context must both fit.
    "nvidia": [(22, QWEN3_30B), (14, QWEN3_14B), (10, QWEN3_8B_LONG), (7, QWEN3_8B_SHORT), (0, QWEN3_4B)],
    # Mac with Apple silicon: unified memory. macOS lets the GPU use about
    # two-thirds to three-quarters of it, and the apps you have open need the rest.
    "apple": [(48, QWEN3_30B), (24, QWEN3_14B), (16, QWEN3_8B), (0, QWEN3_4B)],
    # No usable GPU: it runs on the processor, which is slow, so keep it small.
    "cpu": [(0, QWEN3_4B)],
}
KNOWN_MODELS = {m.name: m for tier in MODEL_TIERS.values() for _, m in tier}


def _run(args: list[str]) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=10,
                              creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _system_ram_gb() -> float:
    try:
        if sys.platform == "darwin":
            return int(_run(["sysctl", "-n", "hw.memsize"]).strip() or 0) / 1024**3
        if sys.platform == "win32":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return status.ullTotalPhys / 1024**3
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except (OSError, ValueError, AttributeError):
        return 0.0


def _windows_path_dirs() -> list[str]:
    """The PATH as saved in the registry right now. An app that was already open
    when something was installed still has the old PATH in its own environment."""
    dirs: list[str] = []
    try:
        import winreg
        keys = [(winreg.HKEY_CURRENT_USER, r"Environment"),
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")]
        for root, sub in keys:
            try:
                with winreg.OpenKey(root, sub) as key:
                    value = winreg.QueryValueEx(key, "Path")[0]
                dirs += [os.path.expandvars(d) for d in str(value).split(";") if d.strip()]
            except OSError:
                continue
    except ImportError:
        pass
    return dirs


def _nvidia_smi() -> Optional[str]:
    exe = shutil.which("nvidia-smi")
    if exe or sys.platform != "win32":
        return exe
    candidates = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "nvidia-smi.exe",
                  Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe"]
    candidates += [Path(d) / "nvidia-smi.exe" for d in _windows_path_dirs()]
    return next((str(c) for c in candidates if c.is_file()), None)


def _nvidia_vram_registry_gb() -> float:
    """Windows: graphics memory from the display driver's registry entry. Used when
    nvidia-smi can't be found or doesn't answer."""
    best = 0.0
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as cls:
            for i in range(64):
                try:
                    name = winreg.EnumKey(cls, i)
                except OSError:
                    break
                try:
                    with winreg.OpenKey(cls, name) as key:
                        desc = str(winreg.QueryValueEx(key, "DriverDesc")[0])
                        if "nvidia" not in desc.lower():
                            continue
                        size = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0]
                        if isinstance(size, bytes):
                            size = int.from_bytes(size, "little")
                        best = max(best, int(size) / 1024**3)
                except (OSError, ValueError, TypeError):
                    continue
    except (ImportError, OSError):
        pass
    return best


def _nvidia_vram_gb() -> float:
    exe = _nvidia_smi()
    if exe:
        out = _run([exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"])
        sizes = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", out)]
        if sizes:
            return max(sizes) / 1024  # MiB -> GiB; the biggest card
    return _nvidia_vram_registry_gb() if sys.platform == "win32" else 0.0


def detect_memory() -> dict:
    """{"kind": "nvidia" | "apple" | "cpu", "gb": memory that counts, "text": plain words}."""
    from .backends import is_apple_silicon
    if is_apple_silicon():
        gb = _system_ram_gb()
        return {"kind": "apple", "gb": round(gb, 1), "text": f"Apple silicon · {gb:.0f} GB unified memory"}
    vram = _nvidia_vram_gb()
    if vram:
        return {"kind": "nvidia", "gb": round(vram, 1), "text": f"NVIDIA · {vram:.0f} GB graphics memory"}
    gb = _system_ram_gb()
    return {"kind": "cpu", "gb": round(gb, 1), "text": f"No supported GPU · {gb:.0f} GB memory (slow)"}


def choose_local_model(memory: dict, override: str = "") -> LocalModel:
    if override:
        known = KNOWN_MODELS.get(override)
        # Someone else's model: assume a modest context unless we know better.
        return known or LocalModel(override, 0.0, 8192, override)
    for minimum, model in MODEL_TIERS.get(memory.get("kind"), MODEL_TIERS["cpu"]):
        if memory.get("gb", 0) >= minimum:
            return model
    return QWEN3_4B


# ---------------------------------------------------------------- Ollama (LOCAL)

def _http(method: str, path: str, body: Optional[dict] = None, timeout: float = 5.0):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - fixed loopback URL


def find_ollama() -> Optional[str]:
    found = shutil.which("ollama")
    if found:
        return found
    candidates = ["/opt/homebrew/bin/ollama", "/usr/local/bin/ollama",
                  "/Applications/Ollama.app/Contents/Resources/ollama"]
    if sys.platform == "win32":
        # winget installs Ollama for this user; an admin install goes to Program Files.
        candidates = [str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"),
                      str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Ollama" / "ollama.exe")]
        candidates += [str(Path(d) / "ollama.exe") for d in _windows_path_dirs()]
    return next((c for c in candidates if Path(c).is_file()), None)


def ollama_version() -> Optional[str]:
    try:
        with _http("GET", "/api/version", timeout=2) as r:
            return json.loads(r.read()).get("version") or "?"
    except (OSError, ValueError):
        return None


def start_ollama(wait: float = 12.0) -> bool:
    """Start Ollama's background server if it is installed but not running."""
    if ollama_version():
        return True
    exe = find_ollama()
    if not exe:
        return False
    try:
        kwargs = {"creationflags": NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, **kwargs)
    except OSError:
        return False
    end = time.time() + wait
    while time.time() < end:
        if ollama_version():
            return True
        time.sleep(0.5)
    return False


def installed_models() -> list[str]:
    try:
        with _http("GET", "/api/tags", timeout=4) as r:
            return [m.get("name", "") for m in json.loads(r.read()).get("models", [])]
    except (OSError, ValueError):
        return []


def has_model(name: str, models: Optional[list[str]] = None) -> bool:
    models = installed_models() if models is None else models
    return name in models or (":" not in name and f"{name}:latest" in models)


def pull_model(name: str, on_progress: Callable[[float, str], None], stop: threading.Event) -> None:
    """Download a model once (this is the only time LOCAL uses the internet)."""
    try:
        with _http("POST", "/api/pull", {"model": name, "stream": True}, timeout=60) as r:
            for raw in r:
                if stop.is_set():
                    raise BriefError("Download stopped. It continues where it left off next time.")
                line = json.loads(raw or b"{}")
                if line.get("error"):
                    raise BriefError(f"The model download failed: {line['error']}")
                total, done = line.get("total") or 0, line.get("completed") or 0
                on_progress(done / total if total else 0.0, str(line.get("status", "")))
    except urllib.error.URLError as exc:
        raise BriefError("Can't reach Ollama to download the model. Is the internet on?") from exc


def _strip_thinking(text: str) -> str:
    return re.sub(r"(?s)<think>.*?</think>\s*", "", text).strip()


class OllamaEngine:
    name = "local"
    online = False

    def __init__(self, model: LocalModel):
        self.model = model
        self.context_tokens = model.context
        self.speed_key = "local:" + model.name
        self.last_stats: Optional[dict] = None  # measured speeds of the last request (for TIME LEFT)

    def complete(self, system: str, user: str, max_tokens: int, on_text: OnText,
                 stop: threading.Event) -> str:
        body = {
            "model": self.model.name,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": True,
            "think": False,          # Qwen3: answer directly, no hidden reasoning
            "keep_alive": "10m",
            "options": {
                "num_ctx": self.context_tokens,   # ALWAYS set: the default would cut long input
                "num_predict": max_tokens,
                "temperature": 0.3,
            },
        }
        parts: list[str] = []
        final: dict = {}
        try:
            with _http("POST", "/api/chat", body, timeout=900) as r:
                for raw in r:
                    if stop.is_set():
                        raise BriefError("Stopped.")
                    line = json.loads(raw or b"{}")
                    if line.get("error"):
                        raise BriefError(f"The local AI reported a problem: {line['error']}")
                    piece = (line.get("message") or {}).get("content", "")
                    if piece:
                        parts.append(piece)
                        on_text(piece)
                    if line.get("done"):
                        final = line
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise BriefError(f"The local model {self.model.name} isn't downloaded yet. "
                                 "Click SET UP LOCAL AI on the BRIEF tab.") from exc
            raise BriefError(f"The local AI returned an error ({exc.code}).") from exc
        except urllib.error.URLError as exc:
            raise BriefError("The local AI (Ollama) isn't running. Open Ollama, or click "
                             "CHECK on the BRIEF tab to start it.") from exc
        except TimeoutError as exc:
            raise BriefError("The local AI took too long to answer. Try a shorter brief type, "
                             "or CLAUDE.") from exc
        # Ollama reports how long reading (prompt) and writing took, in nanoseconds.
        # Loading the model into memory counts as reading: the user waits for both.
        ns = 1e9
        self.last_stats = {
            "read_tokens": final.get("prompt_eval_count", 0),
            "read_seconds": (final.get("prompt_eval_duration", 0) + final.get("load_duration", 0)) / ns,
            "write_tokens": final.get("eval_count", 0),
            "write_seconds": final.get("eval_duration", 0) / ns,
        }
        # Honesty check: if the prompt used the whole context, Ollama dropped part of it.
        if final.get("prompt_eval_count", 0) >= self.context_tokens - 16:
            raise ContextOverflow("The transcript part was too long for the local model.")
        return _strip_thinking("".join(parts))


# ---------------------------------------------------------------- Claude (online)

def explain_claude_error(exc: Exception) -> str:
    """Turn an SDK error into one plain sentence."""
    import anthropic
    if isinstance(exc, anthropic.AuthenticationError):
        return ("Claude didn't accept the API key. Copy a new key from console.anthropic.com "
                "› API keys and save it again on the BRIEF tab.")
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "This API key isn't allowed to use Claude. Check the key's workspace at console.anthropic.com."
    if isinstance(exc, anthropic.RateLimitError):
        return "Claude is getting too many requests from this key right now. Wait a minute and try again."
    if isinstance(exc, (anthropic.APITimeoutError, anthropic.APIConnectionError)):
        return "Can't reach Claude. Check the internet connection, then try again."
    if isinstance(exc, anthropic.APIStatusError):
        message = str(getattr(exc, "message", "") or exc)
        if exc.status_code == 402 or "credit" in message.lower() or "billing" in message.lower():
            return "Your Anthropic account is out of credit. Add credit at console.anthropic.com › Billing."
        if exc.status_code in (500, 502, 503, 504, 529):
            return "Claude is overloaded or down for a moment. Try again in a few minutes."
        return f"Claude couldn't do this request ({exc.status_code}): {message[:200]}"
    return f"Claude stopped with an unexpected error: {str(exc)[:200]}"


class ClaudeEngine:
    name = "claude"
    online = True
    context_tokens = 600_000  # of 1M; a 10-hour recording is ~150k tokens

    def __init__(self, api_key: Optional[str], model: str = CLAUDE_MODEL, client=None):
        if not api_key and client is None:
            raise BriefError("Add your Claude API key on the BRIEF tab first (CLAUDE › API KEY).")
        self.model = model
        self._client = client
        self._key = api_key
        self.speed_key = "claude:" + model
        self.last_stats: Optional[dict] = None

    def _make_client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise BriefError("The Claude add-on isn't installed. Run the update, then try again.") from exc
            self._client = anthropic.Anthropic(api_key=self._key, max_retries=2, timeout=600.0)
        return self._client

    def complete(self, system: str, user: str, max_tokens: int, on_text: OnText,
                 stop: threading.Event) -> str:
        client = self._make_client()
        started, first_text, chars = time.time(), None, 0
        try:
            with client.beta.messages.stream(
                model=self.model,
                max_tokens=max(max_tokens, 32000),  # room for Claude's thinking plus the brief
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "high"},
                # If a safety check declines, Anthropic retries on a suitable model in the same call.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                for event in stream:
                    if stop.is_set():
                        raise BriefError("Stopped.")
                    if event.type == "content_block_start" and getattr(event.content_block, "type", "") == "fallback":
                        on_text("\x00reset")  # the preview restarts with the fallback model's text
                    elif event.type == "content_block_delta" and getattr(event.delta, "type", "") == "text_delta":
                        first_text = first_text or time.time()
                        chars += len(event.delta.text)
                        on_text(event.delta.text)
                message = stream.get_final_message()
            ended = time.time()
            usage = getattr(message, "usage", None)
            if first_text:  # reading (and thinking) = until the first word; writing = after it
                self.last_stats = {
                    "read_tokens": getattr(usage, "input_tokens", 0) or len(user) / 3,
                    "read_seconds": first_text - started,
                    "write_tokens": chars / 3,
                    "write_seconds": ended - first_text,
                }
        except BriefError:
            raise
        except Exception as exc:  # anthropic.* errors -> plain words
            raise BriefError(explain_claude_error(exc)) from exc

        if message.stop_reason == "refusal":
            raise BriefError("Claude declined to summarize this transcript (a safety check). "
                             "Try the LOCAL engine instead.")
        # Keep only the text written after the last switch to a fallback model.
        blocks = list(message.content)
        last_fallback = max((i for i, b in enumerate(blocks) if getattr(b, "type", "") == "fallback"), default=-1)
        text = "".join(b.text for b in blocks[last_fallback + 1:] if getattr(b, "type", "") == "text").strip()
        if message.stop_reason == "max_tokens":
            text += "\n\n_(The brief hit its length limit and may end early.)_"
        if not text:
            raise BriefError("Claude returned an empty answer. Try again.")
        return text
