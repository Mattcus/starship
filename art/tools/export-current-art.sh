#!/bin/zsh
# Exports the app's current art (every room, furniture piece, crew part, decoration and garment) as vector PDFs
# plus manifest.json into art/current/, for the Illustrator library. See docs/art-assets.md.
set -e
ROOT="${0:A:h:h:h}"
OUT="$ROOT/art/current"
rm -rf "$OUT" && mkdir -p "$OUT"
# Every SF Symbol the app names, for the reference sheet.
grep -rhoE '"[a-z][a-z0-9]*(\.[a-z0-9]+)*"' "$ROOT/ios/Starship" "$ROOT/ios/StarshipWatch" | tr -d '"' | sort -u > "$OUT/symbols.txt"
cd "$ROOT/ios"
TEST_RUNNER_STARSHIP_ART_EXPORT="$OUT" xcodebuild -project Starship.xcodeproj -scheme Starship \
  -destination "${STARSHIP_SIM:-platform=iOS Simulator,name=iPhone 17}" -derivedDataPath "${STARSHIP_DD:-$ROOT/.build-art}" \
  test -only-testing:StarshipTests/ArtExport 2>&1 | grep -E "error:|Test run with|✘|passed|failed" || true
find "$OUT" -name "*.pdf" | wc -l | xargs echo "PDFs exported:"
