#!/bin/zsh
set -u

PROJECT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
BACKEND_DIR="$PROJECT_DIR/backend"
FRONTEND_DIR="$PROJECT_DIR/frontend"
PYTHON="$BACKEND_DIR/.venv/bin/python"
OLLAMA_STARTED_BY_LAUNCHER=""
STARSHIP_HTTPS_SERVE="false"

pause_on_exit() {
  if [[ -n "$OLLAMA_STARTED_BY_LAUNCHER" ]]; then
    kill "$OLLAMA_STARTED_BY_LAUNCHER" >/dev/null 2>&1 || true
  fi
  echo
  read -r "reply?Press Return to close this window..."
}
trap pause_on_exit EXIT

fail() {
  print -u2 "STARSHIP could not start: $1"
  exit 1
}

[[ -x "$PYTHON" ]] || fail "the backend Python environment is missing. See README.md for setup."
command -v npm >/dev/null 2>&1 || fail "Node.js and npm are not installed or not on PATH."
command -v ollama >/dev/null 2>&1 || print "Ollama CLI not found; local AI requests will be unavailable."

print "Preparing STARSHIP frontend…"
(cd "$FRONTEND_DIR" && npm run build) || fail "the frontend build failed. Review the build messages above."

if command -v ollama >/dev/null 2>&1; then
  if ! curl --silent --fail --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    if pgrep -x ollama >/dev/null 2>&1; then
      print "Ollama is running but its local API is not responding yet."
    else
      print "Starting Ollama…"
      ollama serve >/tmp/starship-ollama.log 2>&1 &
      OLLAMA_STARTED_BY_LAUNCHER=$!
      for _ in {1..15}; do
        curl --silent --fail --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break
        sleep 1
      done
    fi
  fi
  if curl --silent --fail --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    print "Ollama is available. The configured model must already be installed; this launcher will not download models."
    if ollama list 2>/dev/null | tail -n +2 | grep -q .; then
      print "At least one local model is installed."
    else
      print "No local Ollama models are installed yet; local AI needs a model configured in backend/.env."
    fi
  else
    print "Ollama did not become available. STARSHIP will start, but local AI features may be offline."
  fi
fi

if command -v tailscale >/dev/null 2>&1; then
  if ! tailscale status >/dev/null 2>&1; then
    if [[ -d "/Applications/Tailscale.app" ]] || [[ -d "$HOME/Applications/Tailscale.app" ]]; then
      print "Opening Tailscale. Sign in if macOS asks; STARSHIP will still run locally."
      open -a Tailscale >/dev/null 2>&1 || true
    else
      print "Tailscale is installed but not connected; STARSHIP will still run locally."
    fi
  else
    print "Tailscale is connected."
  fi

  serve_status="$(tailscale serve status 2>/dev/null || true)"
  if print -r -- "$serve_status" | grep -Fq 'proxy http://127.0.0.1:8080'; then
    # Keep the existing STARSHIP route, but make it survive this launcher closing.
    if tailscale serve --bg 8080 >/dev/null 2>&1; then
      print "Tailscale Serve is enabled for STARSHIP and will persist in the background."
      tailscale serve status
      STARSHIP_HTTPS_SERVE="true"
    else
      print "The existing Tailscale route is present, but could not be made persistent. Run: tailscale serve --bg 8080"
    fi
  elif [[ -z "$serve_status" ]] || print -r -- "$serve_status" | grep -Eiq 'no serve|not serving|no serve config'; then
    if tailscale serve --bg 8080; then
      print "STARSHIP is available to your tailnet at the Tailscale HTTPS address shown above."
      STARSHIP_HTTPS_SERVE="true"
    else
      print "Tailscale Serve could not be enabled. STARSHIP will remain available locally; check Tailscale sign-in and HTTPS setup."
    fi
  else
    print "An existing Tailscale Serve configuration was found and left unchanged. If it does not already proxy 127.0.0.1:8080, configure that route manually."
  fi
else
  print "Tailscale CLI not found; STARSHIP will run locally, without tailnet access."
fi

print "Starting STARSHIP at http://127.0.0.1:8080"
print "Keep this window open while using STARSHIP. Press Control-C to stop the backend."
cd "$BACKEND_DIR"
if [[ "$STARSHIP_HTTPS_SERVE" == "true" ]]; then
  export COOKIE_HTTPS_ONLY=true
fi
"$PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port 8080
