# Changelog

All notable changes to AV Transcriber. Newest first.

## 2.2.6 — ＋ FILES works again

- **Fixed:** clicking **＋ FILES** showed "Video & audio (*.mov;…) is not a
  valid file filter" and added nothing. The app window's file picker
  (pywebview) doesn't allow "&" in the filter's name. It is now "Video and
  audio files", built from the list of supported formats, and a test checks
  it against pywebview's own rule. Drag and drop and ＋ FOLDER were not affected.

## 2.2.5 — Brief progress and time left, a coin-spin logo

- The BRIEF tab now shows **PROGRESS · ELAPSED · TIME LEFT** while a brief is
  made, and the bar keeps moving. Before, it only moved once words appeared,
  so a local model that was still reading the transcript (or loading into
  memory) looked stuck at 0%.
- The steps say what is happening: "Reading the whole transcript", then
  "Writing the brief" (or "Reading part 2 of 4" / "Making notes on part 2 of 4").
  While the AI reads, the bar shimmers.
- TIME LEFT is based on this computer's measured reading and writing speed,
  remembered between briefs (in the app data folder, `brief_speeds.json`).
  The very first brief on a computer shows "--:--:--" until the first words
  appear, because there is nothing to measure yet.
- The S logo in the drop zone now spins 360° from left to right, like a coin
  turning on a table, once every 8 seconds (2.2.3 tumbled it top-over-bottom).
  It stays still when "Reduce motion" / "Animation effects" is off.

## 2.2.4 — PayPal in Help

- **Help › Privacy & updates** now shows the PayPal button next to Buy Me a
  Coffee. It opens paypal.me in your web browser; the app itself still never
  goes online for transcription.

## 2.2.3 — A 3D logo turn

- The S logo in the drop zone now turns in 3D, front to back: its top edge
  tips toward you, it goes edge-on, shows its back, and comes round again,
  once every 12 seconds. (2.2.2 turned it flat, counterclockwise.) It stays
  still when the computer's "Reduce motion" / "Animation effects" setting is off.

## 2.2.2 — Setup offers local AI

- The normal setup (and so every update) now ends by **offering** to set up
  LOCAL briefs, with the model and size picked for the computer, e.g.
  "qwen3:4b (about 2.5 GB, one time) for NVIDIA · 6 GB graphics memory".
  Type **Y** to install Ollama and download the model right away; press Enter
  to skip. Nothing large is downloaded without a Y, and the question no longer
  appears once LOCAL briefs are ready. `setup_local_ai` still works on its own.
- **Faster buttons:** BRIEF TYPE, ENGINE and other choices now light up the
  moment you click (they used to wait up to 1.5 s for the next status update).
- **Drop zone:** the file-type list keeps clear of the dashed edge at any panel
  width, and the S logo turns slowly inside its orbits (it stays still when
  the computer's "Reduce motion" setting is on).

## 2.2.1 — Adjustable panels, sturdier local-AI setup

- **Panel divider:** the queue rack and the side panel now share the window
  50 / 50, with a bar between them. Drag it to give either panel more room;
  double-click for 50 / 50 again; arrow keys work too. The width is remembered.
  Each panel keeps a minimum width, so nothing is cut off.
- **Fixed:** a long folder path made the queue rack's content wider than the
  panel, which pushed the row status and buttons (and "0M AUDIO") out of view.
- **Local AI on Windows:** the app now also finds Ollama in Program Files and in
  the PATH saved in the registry (an app that was already open doesn't see a
  PATH change). The graphics memory is also read from the driver's registry
  entry when `nvidia-smi` can't be found, so an NVIDIA PC no longer falls back
  to the smallest model.
- **Local AI setup:** `setup_local_ai` now refreshes the PATH after installing
  Ollama, looks in both install folders, keeps going if the download is
  skipped, ends with a check (where Ollama is, whether it runs, which models are
  downloaded) and saves everything to a log
  (`%LOCALAPPDATA%\AV Transcriber\setup_local_ai.log` or
  `~/Library/Logs/AV Transcriber setup_local_ai.log`). The BRIEF tab says what
  it found and where the log is.

## 2.2.0 — BRIEF: summaries of finished transcripts

- **New BRIEF tab.** Turns a finished transcript into a short brief, saved as
  `<file>.brief.md` next to the other outputs (or in the custom output folder):
  summary, who's who, key points, decisions, numbers/dates/money, promises, next
  steps per person (the user's first), open questions and, if wanted, a draft
  follow-up message. OPEN / COPY / SHOW IN FINDER buttons, live progress, and
  the brief appears as it is written.
- **Who's who without speaker labels:** the AI infers speakers from the words.
  Set **Your name** so it knows which speaker is you; it marks uncertain guesses.
- **Brief types:** Client call, Conversation / mentoring and General. Their
  wording lives in one plain text file, `brief_prompts.toml`, which updates never
  overwrite.
- **Two engines, one switch:**
  - **LOCAL · OFFLINE** (default, free): Ollama on 127.0.0.1 with a Qwen3 model
    picked by memory (VRAM on NVIDIA, unified memory on a Mac). The context
    length is set on every request. A transcript longer than the context is read
    in overlapping parts, each part becomes notes, and the notes are combined.
    If a part still fills the context, it retries with smaller parts.
    Opt-in setup: `setup_local_ai.command` (Mac, Homebrew) and
    `setup_local_ai.bat` (Windows, winget) install Ollama and ask before the
    one-time model download (2.5–19 GB). The normal setup downloads nothing extra.
  - **CLAUDE · ONLINE** (opt-in): the official `anthropic` SDK (pinned),
    `claude-opus-5-5`, streaming. The API key is entered in the app and kept
    only in the per-user app data folder (never in the project folder, never
    logged, never sent to the page in full). Before each brief the app shows
    that the transcript text (never audio) goes to Anthropic. Plain-language
    errors for a missing or bad key, no internet, rate limits, no credit and
    refusals.
- **Honest NETWORK readout:** it turns amber and says ONLINE · CLAUDE while a
  Claude brief runs, and ONLINE · DOWNLOAD while the local model downloads.
- **Make a brief after transcribing** switch. LOCAL briefs wait until the batch
  is finished, so they don't compete with Whisper for the GPU. One failed brief
  never stops the next.
- **Command line:** `transcribe.py --brief local|claude [--brief-type client]`, and
  `python -m avtool.brief` for transcripts you already have (`--setup`, `--status`).
- Help Center: a new Brief section, troubleshooting and FAQ entries; the tour
  mentions BRIEF. On a narrow side panel the five tab names shorten.
- Tests: `tests/test_brief.py` (stand-in engines and a fake local Ollama server,
  no network): full coverage of long transcripts, API key storage, route
  security, the online confirmation, and the tab itself.

## 2.1.1 — Time left, a deeper sky, support links

- **Fixed: TIME LEFT stayed on "CALC…"** until the first file finished, which
  could take an hour with a long recording. It now appears a few seconds into
  transcribing, counts down smoothly and gets steadier as it learns the speed.
  PROGRESS is now weighted by audio length, so a 56-minute file counts more than
  a 15-minute one. The readout can no longer be cut off when the window is resized.
- **Sky:** a faint spiral galaxy turning very slowly, shooting stars and the odd
  bright fireball, a slow comet now and then, and Voyager 1 drifting across the
  top, barely visible. All of it stays still when "Reduce motion" is on.
- **Header:** the AV TRANSCRIBER title and subtitle are centered between the
  logo and the readouts, and the title is 10% larger.
- **Help › Privacy & updates:** buttons to open AV Transcriber on GitHub and
  see what's new, plus Buy Me a Coffee and PayPal buttons. They open in the web
  browser, and the app can open only these fixed addresses.

## 2.1.0 — Voice Memos and public release

- **New format: `.caf`** (Apple Core Audio Format), as saved by Voice Memos and
  other Apple apps. Tested with Apple Lossless, Opus, PCM and IMA4 audio inside
  CAF, through both engines.
- Public release: showcase README, example glossary, docs moved to `docs/`,
  PolyForm Noncommercial license.

## 2.0.1 — Windows engine fix

- **Fixed:** on Windows every file failed with
  `open() got an unexpected keyword argument 'metadata_errors'`. faster-whisper
  1.2.1 passes an option to PyAV that PyAV 19 removed. The app now hands the
  audio to the engine directly, so PyAV never reads audio.
- **Locked versions:** `constraints.txt` pins the tested library set; both setup
  scripts install with it, so a future library release can't break the app the
  same way.
- **GPU safety net:** a GPU check in a throwaway process on the first START of
  each session (a missing cuDNN/cuBLAS can otherwise crash the app), a float32
  fallback for cards without fast float16, a CPU fallback with the reason in the
  log, and a mid-file CPU retry if the GPU fails.
- Windows setup warns when the app folder is inside OneDrive.
- `tests/test_engine.py` runs the **real** faster-whisper engine end to end with a
  tiny model built locally (`tests/tiny_whisper.py`).

## 2.0.0 — AV Transcriber: glass, bigger type, Windows

- Renamed to **AV Transcriber**.
- **Glass UI:** a soft nebula behind blurred, tinted panels with lit rims.
- **Text size:** S / M / L / XL (M = +20% by default) plus ⌘/Ctrl +, −, 0;
  every size follows one setting. Dim text passes WCAG AA contrast. Layout
  adapts at every text size (container queries).
- **Windows 10/11:** `setup_windows.bat` (ffmpeg + Python via winget, NVIDIA CUDA
  engine auto-detected, Desktop and Start-menu shortcuts), `update_windows.bat`,
  Windows wording (File Explorer, Ctrl, PC), long-path support, no flashing
  console windows.
- **Fixed:** the Help pop-up's styles leaked into the Glossary tab and covered it.
- Help Center is a native `<dialog>`.

## 1.2 — Guided tour, Help Center

- **Fixed:** on a Mac, files failed with `No such file or directory: 'ffmpeg'` when
  the app was opened from Finder (apps started from Finder don't see Homebrew's
  folder). The engine now gets the audio directly.
- First-launch guided tour and a searchable Help Center: every control, editor
  guides (Premiere, CapCut, DaVinci, Final Cut, Word), tips, FAQ, troubleshooting.
- Keyboard shortcuts.

## 1.1 — Logo and space theme

- The logo, an animated starfield (pauses when hidden, respects Reduce motion),
  and a new app icon.

## 1.0 — The app

- Plugin-style window: queue rack, START/STOP with a live meter and time left,
  settings (quality knob, language, captions, switches, output folder, formats),
  glossary editor, transcript viewer, log.
- Private local engine: listens on 127.0.0.1 only, with a per-launch secret key.

## 0.3 — The engine

- Batch transcription of `.mov .mp4 .mkv .webm .wmv .mp3 .wav .flac .aac .m4a`.
- Streams big files (a 1.3 GB video uses ~50 MB of memory), probes every file,
  one bad file never stops the batch, resume after stopping, glossary, subtitles
  sized for editors (≤42 characters × 2 lines, ≤7 s), keep-awake, disk check.

---

## How it's tested

`python -m pytest -q` runs:

- the whole pipeline on generated clips of every format (including damaged files,
  silent clips, files with no audio, two-track files and odd file names), using a
  quick stand-in engine;
- the **real faster-whisper engine** with a tiny randomly-initialised model built
  on the fly (its words are gibberish by design; it proves the plumbing);
- the app's local server: security checks, queue, start/stop/resume, settings,
  glossary, viewer;
- briefs, with stand-in LOCAL and CLAUDE engines (no network, no model).

The Mac engine (mlx-whisper) was checked the same way with a tiny random MLX model.
Real-model accuracy and speed are checked by hand on Apple-silicon and NVIDIA machines.

## Known limits

- No speaker labels yet (who said what). Briefs infer who's who from the words.
- Briefs are written by an AI: names, numbers and dates should be checked
  against the transcript. LOCAL models are smaller than Claude and less exact.
- On Windows, drag and drop works for files; use **＋ FOLDER** for folders.
- `.caf` files with AAC audio are read the same way as the tested codecs, but
  couldn't be generated for the automated tests.
