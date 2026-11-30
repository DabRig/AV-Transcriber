<p align="center">
  <img src="docs/media/banner.svg" alt="AV Transcriber: turn videos and voice memos into transcripts and subtitles, 100% offline" width="100%">
</p>

<p align="center">
  <a href="#-install-on-a-mac"><img alt="macOS" src="https://img.shields.io/badge/macOS-Apple%20silicon%20%26%20Intel-0A84FF?style=for-the-badge&logo=apple&logoColor=white"></a>
  <a href="#-install-on-windows"><img alt="Windows 10/11 with NVIDIA" src="https://img.shields.io/badge/Windows-10%20%2F%2011-8B5CF6?style=for-the-badge&logo=windows&logoColor=white"></a>
  <a href="#-faq"><img alt="100% offline" src="https://img.shields.io/badge/100%25-Offline-14B8A6?style=for-the-badge&logo=shield&logoColor=white"></a>
  <a href="#-what-it-reads-and-writes"><img alt="Reads Apple Voice Memos (.caf)" src="https://img.shields.io/badge/Voice%20Memos-.caf-F43F5E?style=for-the-badge&logo=applepodcasts&logoColor=white"></a>
  <br>
  <img alt="Whisper large-v3-turbo" src="https://img.shields.io/badge/Whisper-large--v3--turbo-111827?style=flat-square&logo=openai&logoColor=white">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="FFmpeg" src="https://img.shields.io/badge/FFmpeg-powered-007808?style=flat-square&logo=ffmpeg&logoColor=white">
  <img alt="NVIDIA CUDA" src="https://img.shields.io/badge/NVIDIA-CUDA-76B900?style=flat-square&logo=nvidia&logoColor=white">
  <a href="LICENSE.md"><img alt="License: PolyForm Noncommercial" src="https://img.shields.io/badge/license-PolyForm%20Noncommercial-EC4899?style=flat-square"></a>
</p>

<h3 align="center">Drop in a folder of videos. Get back transcripts and subtitles.<br>No uploads, no credits, no file-size limits.</h3>

<p align="center">
  <a href="https://github.com/DabRig/av-transcriber/archive/refs/heads/main.zip"><b>⬇️ Download</b></a> ·
  <a href="#-see-it-in-action">See it in action</a> ·
  <a href="#-install-on-a-mac">Install</a> ·
  <a href="#-faq">FAQ</a> ·
  <a href="docs/CHANGELOG.md">What's new</a>
</p>

<br>

<p align="center">
  <img src="docs/media/hero.gif" alt="A batch of six videos and voice memos being transcribed one after another" width="900">
</p>

---

## ✨ Why AV Transcriber

| Feature | What it means for you |
| --- | --- |
| 🔒 **Everything stays on your computer** | Your recordings never leave your machine. Unplug the Wi-Fi and it still works. (The one exception is opt-in: a CLAUDE brief sends transcript text, never audio, and asks first.) |
| 🎬 **Built for editors** | Subtitles drop straight into **Premiere Pro, CapCut and DaVinci Resolve**, plus a reels caption style for vertical video. |
| 🎙️ **Reads what you record** | Camera `.MOV`s, `.mp4`, `.mkv`, podcasts, and **Apple Voice Memos (`.caf`)**. |
| 📦 **Handles huge batches** | A 3 GB video uses about 50 MB of memory. Point it at a drive full of footage and walk away. |
| ⚡ **Fast on the GPU you have** | Apple-silicon Macs use the MLX engine; Windows PCs with an NVIDIA card use CUDA. |
| 🛟 **Never loses work** | Stop any time and START picks up where it left off. One broken file never stops the batch. |
| 🔤 **Spells your names right** | A glossary of people, brands and products, with automatic fixes for words it keeps mishearing. |
| 📝 **Briefs of long calls** | One click turns an hour-long call into a summary, who's who, key points, decisions, numbers, promises, next steps for each person and open questions. Free and offline (LOCAL), or best quality with Claude (online, opt-in). |
| 💸 **Free for personal use** | No accounts, no subscriptions, no per-minute fees. Free for personal and other non-commercial use ([license](#-license)). |

---

## 🎥 See it in action

<table>
<tr>
<td width="50%" valign="top">

### 🗂️ The queue rack
Drag in files or whole folders. Every row shows its length, a live progress bar
and a status light: **DONE**, **NO AUDIO** or **FAILED**, with the reason on hover.
Drag the bar between the queue and the side panel to give either one more room
(double-click it for 50 / 50).

<img src="docs/media/queue.gif" alt="Adding a folder of files to the queue" width="100%">

</td>
<td width="50%" valign="top">

### ▶️ START & STOP
Watch each file go **EXTRACT › TRANSCRIBE › WRITE**, with the percentage and time
left. STOP finishes cleanly; START carries on from there.

<img src="docs/media/transport.gif" alt="Starting, stopping and resuming a batch" width="100%">

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🎛️ Settings
Turn the **quality knob** from Draft to Best, pick the language and caption style,
and flip switches like *Boost quiet voices* and *Include subfolders*.

<img src="docs/media/settings.gif" alt="Turning the quality knob and flipping switches" width="100%">

</td>
<td width="50%" valign="top">

### 🔠 Text size
Four sizes from **S** to **XL**, or ⌘/Ctrl + and −. The whole layout adapts,
even mid-batch.

<img src="docs/media/textsize.gif" alt="Switching the text size from S to XL" width="100%">

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 📖 Glossary
List the names Whisper should spell right. Write `wrong -> Right` to fix a word
it keeps mishearing.

<img src="docs/media/glossary.gif" alt="Adding a name to the glossary and saving it" width="100%">

</td>
<td width="50%" valign="top">

### 🔍 Viewer
Read any finished transcript with timestamps, search it, copy a line, or open the
TXT, SRT or Word file.

<img src="docs/media/viewer.gif" alt="Searching a finished transcript in the viewer" width="100%">

</td>
</tr>
<tr>
<td colspan="2" valign="top">

### ❓ Help Center & guided tour
A searchable manual is built in, with Mac or Windows instructions to match your
computer. A one-minute guided tour runs the first time you open the app.

<p align="center"><img src="docs/media/help.gif" alt="Browsing the built-in Help Center" width="80%"></p>

</td>
</tr>
</table>

---

## 📝 BRIEF: summaries of calls and voice memos

<table>
<tr>
<td width="42%" valign="top">

<img src="docs/media/brief.gif" alt="Making a brief of a made-up client call in the BRIEF tab" width="100%">

</td>
<td valign="top">

After a file is transcribed, the **BRIEF** tab writes a short brief of it, saved
as `<file>.brief.md` next to the transcript. It is made for long calls and voice
memos with two people and no speaker labels:

1. **Summary** in a few sentences
2. **Who's who**: worked out from the words. Set **Your name** so it knows which speaker is you; it says when a guess is uncertain
3. **Key points, decisions, numbers and promises**
4. **Next steps** for each person, yours first
5. **Open questions**
6. *Optional:* a short **follow-up message** to send

Pick a type: **Client call**, **Conversation / mentoring** or **General**. The
wording of each type is in [`brief_prompts.toml`](brief_prompts.toml), a plain
text file you can edit.

| Engine | |
| --- | --- |
| **LOCAL · OFFLINE** (default) | Free. Runs on your computer with [Ollama](https://ollama.com) and a [Qwen3](https://ollama.com/library/qwen3) model picked for your memory. Nothing leaves your computer. Needs a one-time setup (below). |
| **CLAUDE · ONLINE** (opt-in) | The best quality, with Anthropic's Claude (`claude-opus-5-5`). Needs internet and your own [API key](https://console.anthropic.com) (roughly 10–20 US cents per one-hour call). Sends the transcript **text**, never the audio. It asks before each brief, and the header's NETWORK light says **ONLINE · CLAUDE** while it works. |

</td>
</tr>
</table>

**The whole transcript is always read.** A 56-minute call is about 10,000 words
(about 14,000 tokens). If a transcript is longer than the model can read at once,
the app cuts it into parts that overlap a little, makes notes for each part, then
writes one brief from all the notes.

<details>
<summary><b>Set up LOCAL briefs (optional, one time)</b></summary>

The normal setup does **not** download the brief model without asking, because
it is large. At the end of setup (and of every update) it asks
"Set up LOCAL briefs now?": type **Y** to do it then. Or, any time:

- **Mac:** in Terminal, inside the project folder: `bash setup_local_ai.command`
- **Windows:** double-click **`setup_local_ai.bat`**

It installs Ollama (with Homebrew or winget), shows the model it picked and its
size, and asks before downloading. Then click **CHECK AGAIN** on the BRIEF tab.
The model is picked by memory: unified memory on a Mac, graphics memory (VRAM)
on an NVIDIA PC.

| Memory | Model | Download | Reads at once |
| --- | --- | --- | --- |
| Mac 8 GB · NVIDIA under 7 GB · no NVIDIA card | Qwen3 4B | 2.5 GB | 8k tokens |
| NVIDIA 7–9 GB | Qwen3 8B | 5.2 GB | 12k tokens |
| Mac 16 GB · NVIDIA 10–13 GB | Qwen3 8B | 5.2 GB | 16–24k tokens |
| Mac 24–47 GB · NVIDIA 14–21 GB | Qwen3 14B | 9.3 GB | 24k tokens |
| Mac 48 GB+ · NVIDIA 22 GB+ | Qwen3 30B-A3B | 19 GB | 32k tokens |

The context length is set on every request, so long input is never cut off
silently. To choose another Ollama model, set `brief_local_model` in `config.toml`.
</details>

<details>
<summary><b>Add a Claude API key (for CLAUDE briefs)</b></summary>

1. At [console.anthropic.com](https://console.anthropic.com), add a little credit under **Billing**, then create a key under **API keys**.
2. In the BRIEF tab, choose **CLAUDE**, paste the key and click **SAVE KEY**.

The key is stored only in your private app folder
(`~/Library/Application Support/AV Transcriber` on a Mac,
`%LOCALAPPDATA%\AV Transcriber` on Windows): never in the project folder, never
in the log, and never shown in full again.
</details>

---

## 📼 What it reads and writes

**Reads**

| Kind | Formats |
| --- | --- |
| 🎬 Video | `.mov` `.mp4` `.mkv` `.webm` `.wmv` (upper-case `.MOV` from cameras and iPhones too) |
| 🎧 Audio | `.mp3` `.wav` `.flac` `.aac` `.m4a` |
| 🎙️ Voice Memos | `.caf` (Apple Core Audio, as saved by Voice Memos and other Apple apps) |

**Writes, for every file** (the full name is kept, so `talk.mov` and `talk.mp4` never overwrite each other):

| File | Use it for |
| --- | --- |
| `talk.mov.txt` | Reading: clean paragraphs, no timestamps |
| `talk.mov.timestamped.txt` | Finding moments: every line starts with `[HH:MM:SS]` |
| `talk.mov.srt` | **Subtitles for Premiere / CapCut / DaVinci**: ≤ 42 characters per line, ≤ 2 lines, ≤ 7 seconds each |
| `talk.mov.vtt` | Subtitles for web video players |
| `talk.mov.docx` | A Word document with a timestamp per paragraph (export to PDF from Word or Pages) |
| `talk.mov.json` | Full data with word-level timings. It also marks the file as finished. |
| `talk.mov.brief.md` | Only when you make a brief: the summary, next steps and open questions ([BRIEF](#-brief-summaries-of-calls-and-voice-memos)) |

Transcripts are saved **next to each video** unless you pick another folder in SETTINGS.

---

## 🧭 How it works

```mermaid
flowchart LR
    A["🎬 Your video<br>or voice memo"] --> B["🔎 Probe<br>(check it has audio)"]
    B --> C["🎚️ Extract audio<br>(FFmpeg, streamed)"]
    C --> D["🧠 Whisper<br>(on your GPU)"]
    D --> E["🔤 Glossary &<br>clean-up"]
    E --> F["📄 TXT · SRT · VTT<br>DOCX · JSON"]
    C -. "temp audio deleted<br>after each file" .-> G["🗑️"]
```

1. **Probe:** every file is checked first. One with no audio is skipped, and a damaged one is marked FAILED while the batch carries on.
2. **Extract:** FFmpeg streams just the audio (about 115 MB per hour of video) into a temporary file. The video is never loaded into memory.
3. **Transcribe:** OpenAI's Whisper *large-v3-turbo* model runs on your own GPU.
4. **Clean up:** your glossary fixes names, and the lines Whisper sometimes invents over silence are filtered out.
5. **Write:** all outputs are written safely (never half-finished files), then the temporary audio is deleted.

---

## 📋 What you need

| | 🍎 Mac | 🪟 Windows |
| --- | --- | --- |
| **System** | macOS on an Apple-silicon Mac (M1 or newer) for full speed. Intel Macs work, more slowly. | Windows 10 or 11, 64-bit |
| **Graphics** | Built in | An **NVIDIA** card with 4 GB+ of video memory for full speed. Without one it runs on the CPU, more slowly. |
| **Memory (RAM)** | 8 GB or more | 8 GB or more |
| **Free disk space** | About 4 GB for the app and the speech model | About 5 GB for the app, the NVIDIA engine and the speech model |
| **Internet** | Only during setup (about 2 GB of downloads) | Only during setup (about 3.5 GB of downloads) |
| **Optional: LOCAL briefs** | 8 GB+ memory (16 GB+ recommended), 3–20 GB more disk for the model | An NVIDIA card with 8 GB+ recommended, 3–20 GB more disk for the model |
| **Optional: CLAUDE briefs** | Internet and a Claude API key | Internet and a Claude API key |

While it works, it also needs a little room for the temporary audio of the file it's
on (about 115 MB per hour of video). It's deleted after each file.

---

## 🍎 Install on a Mac

> Best on an **Apple-silicon Mac (M1 or newer)**, which uses the fast MLX engine. Intel Macs work too, on the CPU (slower). Internet is needed for setup only. About 15 minutes.

1. **Download** the [ZIP](https://github.com/DabRig/av-transcriber/archive/refs/heads/main.zip), double-click it in Downloads, and move the unzipped folder into **Documents**.
2. **Open Terminal:** press ⌘ Space, type `Terminal`, press Enter.
3. Type `cd ` (with a space after it), **drag the project folder** from Finder into the Terminal window, and press Enter.
4. Type this and press Enter:

   ```
   bash setup_mac.command
   ```

   It installs Homebrew, **FFmpeg**, **Python 3.12**, the **MLX Whisper** engine and the **large-v3-turbo** model (about 1.6 GB), then builds **AV Transcriber.app**. If it asks for your Mac password, type it and press Enter (nothing appears while you type; that's normal).
5. Double-click **AV Transcriber.app** in the project folder and drag it to your Dock. The first time, macOS may ask to let it use files on an external drive: click **Allow**.

When setup finishes you'll see a checklist of ✓ marks. If one shows ✗, the line under it says how to fix it.

*Optional:* at the end, setup offers to set up offline briefs (it asks first, and you can say no). Later: `bash setup_local_ai.command` (see [BRIEF](#-brief-summaries-of-calls-and-voice-memos)).

## 🪟 Install on Windows

> Needs **Windows 10 or 11 (64-bit)**. An **NVIDIA** graphics card makes it much faster, but it also runs on the CPU. About 15–20 minutes.

1. **Download** the [ZIP](https://github.com/DabRig/av-transcriber/archive/refs/heads/main.zip).
2. **Unblock it:** right-click the ZIP › **Properties** › tick **Unblock** › **OK**.
3. **Extract** it and rename the folder to **AV Transcriber**. Put it in your user folder (`C:\Users\you\AV Transcriber`), **not inside OneDrive**: OneDrive would try to upload the app's ~3 GB of engine files.
4. **Double-click `setup_windows.bat`.** It installs FFmpeg and Python 3.12 with winget (Windows' own installer), detects your NVIDIA card, downloads the speech model once, and adds **AV Transcriber** to the Desktop and Start menu. If Windows says *"Windows protected your PC"*, click **More info › Run anyway**.
5. Open **AV Transcriber** from the Start menu and pin it to the taskbar.

The header's ENGINE light should say **CUDA · NVIDIA GPU**. If it says **CPU**, update your NVIDIA driver (528 or newer), restart, and run `setup_windows.bat` again.

*Optional:* at the end, setup offers to set up offline briefs (it asks first, and you can say no). Later: double-click `setup_local_ai.bat` (see [BRIEF](#-brief-summaries-of-calls-and-voice-memos)).

## 🔄 Updating

| Computer | How to update |
| --- | --- |
| 🍎 Mac | In Terminal: `cd ` + drag the project folder + Enter, then `bash update.command` |
| 🪟 Windows | Double-click **update_windows.bat** |

Updates keep your glossary, settings and transcripts.

## 🧹 Uninstalling

Your transcripts are never touched: they live next to your videos (or in the folder you picked).

<details>
<summary><b>🍎 On a Mac</b></summary>

1. Drag the project folder to the Trash, and remove **AV Transcriber** from your Dock.
2. Delete the speech model (about 1.6 GB, stored separately): in Finder press **⌘⇧G**, paste `~/.cache`, press Enter, and move the **huggingface** folder to the Trash. Skip this if another AI app on your Mac uses it.
3. *Optional:* setup installed FFmpeg and Python with Homebrew. If nothing else needs them, run `brew uninstall ffmpeg python@3.12` in Terminal.
4. If you set up LOCAL briefs: run `brew services stop ollama && brew uninstall ollama`, and move `~/.ollama` (the models) to the Trash.
5. If you saved a Claude API key: move `~/Library/Application Support/AV Transcriber` to the Trash.
6. Empty the Trash.
</details>

<details>
<summary><b>🪟 On Windows</b></summary>

1. Delete the **AV Transcriber** folder and the Desktop shortcut. For the Start menu entry: right-click **AV Transcriber** in the Start menu › **Open file location**, and delete the shortcut there.
2. Delete the speech model (about 1.6 GB, stored separately): paste `%USERPROFILE%\.cache` into File Explorer's address bar, press Enter, and delete the **huggingface** folder. Skip this if another AI app on your PC uses it.
3. Delete the app's log and key folder: paste `%LOCALAPPDATA%\AV Transcriber` into the address bar and delete it.
4. *Optional:* setup installed FFmpeg and Python with winget. If nothing else needs them, open **Terminal** or **PowerShell** and run `winget uninstall Gyan.FFmpeg` and `winget uninstall Python.Python.3.12`. If you set up LOCAL briefs, also run `winget uninstall Ollama.Ollama` and delete `%USERPROFILE%\.ollama` (the models).
</details>

---

## 🎞️ Into your editor

**Premiere Pro:** File › Import the `.srt`, then drag it onto the timeline above the clip. It becomes a captions track you can restyle.

**CapCut (desktop):** drag the `.srt` onto the timeline, or use **Captions › Import captions**. For vertical reels, choose the **Reels** caption style in SETTINGS for short one-line captions.

**DaVinci Resolve:** File › Import › Subtitle, then drag it onto the timeline.

> 💡 The captions start at 00:00:00, so line them up with the start of the clip.

---

## 🙋 FAQ

<details>
<summary><b>Is anything uploaded?</b></summary>

No. The internet is used only during setup, to install the tools and download the
model once. After that the app works fully offline and turns off the model
library's usage statistics.

The one opt-in exception is a **CLAUDE** brief: when you choose it and confirm,
the transcript text (never the audio) is sent to Anthropic. LOCAL briefs stay on
your computer.
</details>

<details>
<summary><b>How do I transcribe my iPhone Voice Memos?</b></summary>

Voice Memos are saved as `.m4a` or `.caf`, and both work. First get them onto your computer:

**On a Mac**
- If your iPhone and Mac use the same Apple Account with iCloud turned on for Voice Memos, your recordings are already in the Mac's **Voice Memos** app. Select them and drag them into AV Transcriber (or into a folder first).
- Or **AirDrop** them from the iPhone: tap a recording › **•••** › **Share** › **AirDrop**.

**On a Windows PC (or any computer)**

In Voice Memos on the iPhone, tap a recording › **•••** › **Share**, then pick whichever is easiest:
- **Blip**, or any other file-transfer app you already use.
- **Save to Files**, to iCloud Drive (then open it on the PC with iCloud for Windows or at icloud.com) or to a USB drive plugged into the iPhone.
- **Email** it to yourself and download the attachment.
- **Dropbox** (or Google Drive / OneDrive): save it there, then download it on the PC.

Then drag the files into AV Transcriber, or use **＋ FILES**.
</details>

<details>
<summary><b>How fast is it?</b></summary>

It depends on your computer. The first file shows the real speed: "12× real time"
means a 48-minute video takes about 4 minutes. Apple-silicon Macs and NVIDIA PCs
run several times faster than real time.
</details>

<details>
<summary><b>Which languages does it understand?</b></summary>

Whisper understands about 99 languages. In SETTINGS, choose **EN** (English), **ES**
(Spanish) or **AUTO**, which detects any of them from the first 30 seconds. On the
command line, `--lang` takes any language code, such as `--lang fr` for French or
`--lang de` for German. Setting the language, rather than AUTO, gives the most
reliable results.
</details>

<details>
<summary><b>Does it label who is speaking?</b></summary>

Not yet. A new paragraph starts after a pause of 2+ seconds, which usually marks a
question or an answer.
</details>

<details>
<summary><b>Quiet audience questions are missing from the transcript.</b></summary>

Turn on **Boost quiet voices** in SETTINGS, tick **Redo finished files**, and run
those files again.
</details>

<details>
<summary><b>It can't write to my external drive.</b></summary>

The drive is probably formatted for Windows (NTFS), which a Mac can only read. Choose
a custom output folder in SETTINGS, or reformat the drive as exFAT so both Mac and
Windows can write to it.
</details>

<details>
<summary><b>A file shows FAILED.</b></summary>

Hover over the status to see why. The details are also in the LOG tab and in
`log.txt` next to the files. Every other file is unaffected.
</details>

<details>
<summary><b>Can I use it from the command line?</b></summary>

Yes. On a Mac run `./Transcribe.command "/path/to/folder"`; on Windows run
`Transcribe.bat "C:\path\to\folder"`. Add `--help` to see every option, such as
`--boost-quiet`, `--captions reels`, `--out`, `--recursive` and `--force`.
Add `--brief local` (or `--brief claude`) to also write a brief of each file.
`python -m avtool.brief --help` makes briefs of transcripts you already have.
</details>

---

## 🛠️ For developers

```
transcribe.py            entry point (python transcribe.py --help)
avtool/gui/              the app: local API server, native window, HTML/CSS/JS
avtool/batch.py          the batch loop: probe, disk check, keep-awake, resume, log
avtool/media.py          scan, ffprobe, streamed ffmpeg audio extraction
avtool/backends.py       engine choice: mlx-whisper / faster-whisper / test engine
avtool/text.py           glossary, phantom-line clean-up, captions, paragraphs
avtool/writers.py        txt / timestamped / srt / vtt / docx / json, atomic writes
avtool/brief.py          BRIEF: transcript -> overlapping parts -> notes -> brief (.brief.md)
avtool/brief_engines.py  LOCAL (Ollama on 127.0.0.1, num_ctx per request) and CLAUDE (anthropic SDK)
avtool/appdata.py        per-user app data folder; the Claude API key lives there
brief_prompts.toml       the brief types and their wording (user-editable)
samples/make_samples.py  builds a test clip for every format
tests/                   python -m pytest -q
```

The tests run without downloading a model: a stand-in engine covers the whole
pipeline, and `tests/test_engine.py` runs the real faster-whisper engine with a
tiny model built locally. `tests/test_brief.py` covers briefs with stand-in
engines (no network, no model), including transcripts far longer than the
context. Set `AVTOOL_DEMO=1` to run the app with sample text and a made-up
brief for screenshots. Design notes: [docs/DESIGN.md](docs/DESIGN.md). History:
[docs/CHANGELOG.md](docs/CHANGELOG.md).

---

## 💙 Credits

- [OpenAI Whisper](https://github.com/openai/whisper) (MIT): the speech model.
- [mlx-whisper](https://github.com/ml-explore/mlx-examples) (MIT) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT): the engines.
- [FFmpeg](https://ffmpeg.org): reads every media format.
- [Ollama](https://github.com/ollama/ollama) (MIT) and [Qwen3](https://github.com/QwenLM/Qwen3) (Apache-2.0): LOCAL briefs.
- [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) (MIT): CLAUDE briefs.
- [pywebview](https://github.com/r0x0r/pywebview) (BSD): the native app window.
- [Inter](https://github.com/rsms/inter) typeface (SIL OFL 1.1), bundled for the app's lettering.
- [Buzz](https://github.com/chidiwilliams/buzz) (MIT) and [Vibe](https://github.com/thewh1teagle/vibe) (MIT) inspired the engine choice and the reels caption preset. Ideas only; no code was copied.

## 📜 License

Free for personal and other **non-commercial** use under the
[PolyForm Noncommercial License 1.0.0](LICENSE.md). The Sebastian Success logo and
app icon are © Sebastian Success, all rights reserved.

Want to use AV Transcriber at a company or for commercial work? Please ask first:
reach out through [my GitHub profile](https://github.com/DabRig).

---

<p align="center">
  Made with 💙 by <a href="https://github.com/DabRig"><b>Sebastian Success</b></a>
</p>

<p align="center">
  If AV Transcriber saved you some time, ⭐ <a href="https://github.com/DabRig/av-transcriber">star the repo</a>, and you can buy me a coffee ☕
</p>

<p align="center">
  <a href="https://buymeacoffee.com/sebastiansuccess"><img src="docs/images/buy-me-a-coffee.svg" alt="Buy me a coffee" width="236" height="56"></a>
</p>

<p align="center">
  <sub>More from me: <a href="https://github.com/DabRig/Desktop-Weather-Radar">🌦️ Desktop Weather Radar</a></sub>
</p>
