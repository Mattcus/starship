#!/bin/zsh
# STARSHIP now runs in the background from the flame icon in the menu bar, and starts when you log in.
# This sets that up the first time, starts it if it's stopped, and opens it in your browser.
PROJECT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
SERVICE="$PROJECT_DIR/backend/scripts/service.sh"
if [[ ! -d "$HOME/Applications/Starship Menu.app" ]]; then
  print "Setting up STARSHIP to run in the background. If macOS asks whether Starship Menu may access Documents, choose Allow."
  zsh "$SERVICE" install
elif [[ "$(zsh "$SERVICE" status)" != "running" ]]; then
  zsh "$SERVICE" start
fi
[[ "$(zsh "$SERVICE" status)" == "running" ]] && open "http://127.0.0.1:8080"
print "You can close this window. Use the flame in the menu bar to stop or restart STARSHIP."
