#!/bin/bash
# AV Transcriber — set up LOCAL briefs (optional, one time).
# Run it by typing:  bash setup_local_ai.command
#
# Installs Ollama (free; it runs AI models on this Mac) with Homebrew, starts
# it in the background, then shows the model picked for this Mac's memory and
# asks before downloading it (2.5–19 GB, one time). After that, LOCAL briefs
# work fully offline. Safe to run again.

set -eo pipefail
cd "$(dirname "$0")"
# Everything shown here is also saved in ~/Library/Logs/AV Transcriber setup_local_ai.log
mkdir -p "$HOME/Library/Logs"
exec > >(tee -a "$HOME/Library/Logs/AV Transcriber setup_local_ai.log") 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M') ==="

bold() { printf "\n\033[1m%s\033[0m\n" "$1"; }
ok()   { printf "  ✓ %s\n" "$1"; }
fail() {
  printf "\n  ✗ %s\n\n" "$1"
  read -r -p "Press Enter to close." _ || true
  exit 1
}

bold "Set up local AI for briefs"
echo "  Needs internet this one time. After this, LOCAL briefs work offline."

[[ -x .venv/bin/python ]] || fail "Run the normal setup first:  bash setup_mac.command"

load_brew() {
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [[ -x "$b" ]]; then eval "$("$b" shellenv)"; return 0; fi
  done
  return 1
}
command -v brew >/dev/null 2>&1 || load_brew || fail "Homebrew is missing. Run the normal setup first:  bash setup_mac.command"

bold "Step 1/2 · Ollama (runs the AI model on this Mac)"
if [[ -d /Applications/Ollama.app ]] || brew list ollama >/dev/null 2>&1; then
  ok "Ollama is already installed"
else
  brew install ollama
fi
if ! curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  if brew list ollama >/dev/null 2>&1; then
    brew services start ollama >/dev/null 2>&1 || true   # also starts it at login
  else
    open -a Ollama 2>/dev/null || true
  fi
  for _ in $(seq 1 20); do
    curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break
    sleep 1
  done
fi
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 || fail "Ollama didn't start. Restart the Mac and run this again."
ok "Ollama is running (only on this Mac: 127.0.0.1)"

bold "Step 2/2 · The model"
.venv/bin/python -m avtool.brief --setup || fail "The model download didn't finish. Run this again: it continues where it stopped."

bold "Check"
.venv/bin/python -m avtool.brief --status || true

bold "Done! In AV Transcriber, open the BRIEF tab and click CHECK AGAIN."
read -r -p "Press Enter to close." _ || true
