#!/bin/zsh
# Run STARSHIP in the background: it starts when you log in and restarts itself if it crashes.
# The "Starship Menu" app in the menu bar runs it. macOS only lets an app read the Documents folder
# once you've allowed it, and a plain background service can't ask, so the app is what keeps it going.
#   service.sh install    build the menu bar app, set it to open at login, and start it
#   service.sh uninstall  remove it (your data is untouched)
#   service.sh start | stop | restart | status | log
# The menu bar app calls `service.sh run`, which prepares everything and then becomes the server.
set -u

BACKEND_DIR="$(cd -- "$(dirname -- "$0")/.." && pwd)"
PROJECT_DIR="$(dirname -- "$BACKEND_DIR")"
FRONTEND_DIR="$PROJECT_DIR/frontend"
PYTHON="$BACKEND_DIR/.venv/bin/python"
LOG="$BACKEND_DIR/logs/starship.log"
LABEL="com.flammington.starship.menu"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
MENU_APP="$HOME/Applications/Starship Menu.app"
DOMAIN="gui/$(id -u)"
PORT=8080
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"

say() { print -r -- "$(date '+%Y-%m-%d %H:%M:%S') $*"; }
loaded() { launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; }
answering() { curl --silent --fail --max-time 3 "http://127.0.0.1:$PORT/api/session" >/dev/null 2>&1; }

prepare_and_run() {
  say "Starting STARSHIP"
  [[ -x "$PYTHON" ]] || { say "The backend Python environment is missing. See README.md for setup."; exit 1; }

  # Rebuild the screens only when the source has changed since the last build.
  if [[ ! -f "$FRONTEND_DIR/dist/index.html" ]] || [[ -n "$(find "$FRONTEND_DIR/src" "$FRONTEND_DIR/public" "$FRONTEND_DIR/index.html" -newer "$FRONTEND_DIR/dist/index.html" -print -quit 2>/dev/null)" ]]; then
    say "Building the frontend"
    (cd "$FRONTEND_DIR" && npm run build) || say "The frontend build failed; serving the last good build."
  fi

  if command -v ollama >/dev/null 2>&1 && ! curl --silent --fail --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && ! pgrep -x ollama >/dev/null 2>&1; then
    say "Starting Ollama"
    nohup ollama serve >>"$BACKEND_DIR/logs/ollama.log" 2>&1 &
  fi

  # Phones reach STARSHIP through Tailscale's HTTPS address. Tailscale keeps the route itself once it's set.
  if command -v tailscale >/dev/null 2>&1; then
    local serve_status
    serve_status="$(tailscale serve status 2>/dev/null || true)"
    if [[ -z "$serve_status" ]] || print -r -- "$serve_status" | grep -Eiq 'no serve|not serving|no serve config'; then
      tailscale serve --bg "$PORT" >/dev/null 2>&1 && serve_status="proxy http://127.0.0.1:$PORT"
    fi
    if print -r -- "$serve_status" | grep -Fq "proxy http://127.0.0.1:$PORT"; then
      export COOKIE_HTTPS_ONLY=true
      say "Tailscale route is on"
    else
      say "Tailscale isn't ready; STARSHIP is available on this Mac only until it is"
    fi
  fi

  cd "$BACKEND_DIR"
  exec "$PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
}

build_menu() {
  local source="$BACKEND_DIR/scripts/menubar"
  mkdir -p "$MENU_APP/Contents/MacOS" "$HOME/Applications"
  swiftc -O -o "$MENU_APP/Contents/MacOS/Starship Menu" "$source/StarshipMenu.swift" || return 1
  sed "s|__SERVICE__|$BACKEND_DIR/scripts/service.sh|" "$source/Info.plist" > "$MENU_APP/Contents/Info.plist"
  codesign --force --sign - "$MENU_APP" >/dev/null 2>&1 || true
}

write_plist() {
  mkdir -p "$(dirname "$PLIST")"
  cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$MENU_APP/Contents/MacOS/Starship Menu</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>ProcessType</key><string>Interactive</string>
</dict>
</plist>
EOF
}

wait_until_answering() {
  for _ in {1..90}; do answering && { print "STARSHIP is running at http://127.0.0.1:$PORT"; return 0; }; sleep 1; done
  print "STARSHIP hasn't answered yet. If macOS asked whether Starship Menu may access Documents, choose Allow. The log is at $LOG"
  return 1
}

case "${1:-}" in
  run) prepare_and_run ;;
  install)
    if answering && ! loaded; then
      print "Another copy of STARSHIP is already running on port $PORT (probably the Launch STARSHIP window). Close it, then run: $0 install"
      exit 1
    fi
    mkdir -p "$BACKEND_DIR/logs"
    build_menu || { print "The menu bar app couldn't be built. Check that Xcode's command line tools are installed."; exit 1; }
    write_plist
    loaded && launchctl bootout "$DOMAIN/$LABEL"
    launchctl bootstrap "$DOMAIN" "$PLIST"
    wait_until_answering ;;
  uninstall)
    loaded && launchctl bootout "$DOMAIN/$LABEL"
    rm -f "$PLIST"
    rm -rf "$MENU_APP"
    print "STARSHIP's menu bar app and login item are removed. Your data is untouched." ;;
  start)
    if loaded; then launchctl kickstart "$DOMAIN/$LABEL"; else launchctl bootstrap "$DOMAIN" "$PLIST"; fi
    wait_until_answering ;;
  stop)
    # Closing the menu bar app stops the server it runs. It returns at the next login, or with `start`.
    loaded && launchctl bootout "$DOMAIN/$LABEL"
    print "STARSHIP is stopped. It starts again when you log in, or with: $0 start" ;;
  restart) launchctl kickstart -k "$DOMAIN/$LABEL"; sleep 2; wait_until_answering ;;
  status) if answering; then print "running"; elif loaded; then print "starting"; else print "stopped"; fi ;;
  log) open -a Console "$LOG" 2>/dev/null || open "$LOG" ;;
  *) print "Usage: $0 install | uninstall | start | stop | restart | status | log"; exit 2 ;;
esac
