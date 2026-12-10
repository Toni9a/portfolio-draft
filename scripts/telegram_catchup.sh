#!/bin/zsh
# Catch up on everything sent to the Telegram capture bot, so Tonidex can find it.
# Run on the Mac (home IP: Instagram/TikTok block GitHub's servers):
#
#   ./scripts/telegram_catchup.sh            # default Gemini cap $0.50
#   ./scripts/telegram_catchup.sh 1.00       # higher cap
#
# 1. watch_videos.py reads Instagram/TikTok links (captions, subtitles; Gemini only for
#    reels with no subtitles), 2. sync_captures.py makes graph nodes for new inbox rows,
# 3-4. text and image tagging (image tagging also writes the look), 5. colours
# (measure_images.py, free), 6. embedding. Steps 2-4 and 6 also run in the Monday GitHub job.
set -e
cd "$(dirname "$0")/.."
PY=.venv/bin/python
[ -x "$PY" ] || { echo "Missing .venv: python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt"; exit 1; }
CAP="${1:-0.50}"

$PY scripts/watch_videos.py --run --limit 100 --max-spend-usd "$CAP"
$PY scripts/sync_captures.py
$PY scripts/tag_captures.py --all
$PY scripts/tag_images.py --all
$PY scripts/measure_images.py
$PY scripts/embed_nodes.py
echo "Done. New Telegram saves are now searchable in Tonidex."
