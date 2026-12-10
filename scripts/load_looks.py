#!/usr/bin/env python3
"""
load_looks.py: write look descriptions from a look pass into node.look.

Reads ~/Downloads/social_exports/look_pass/out/*.jsonl, one object per line:
  {"node_id": 123, "look": "Poster, grainy blue gradient ...", "style": ["film-grain", ...]}
and stores look + " Style: a, b." in node.look with look_source and look_at.
Clears the node's embedding so the next embed_nodes.py run includes it.

The 2026-12-10 backfill was written by Claude Sonnet sub-agents in Claude Code;
new images get their look from tag_images.py (Gemini).

  .venv/bin/python scripts/load_looks.py [--source claude-sonnet] [--dry-run]
  .venv/bin/python scripts/load_looks.py --dir ~/Downloads/social_exports/look_pass/vout --frames   # video looks
"""
import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
OUT = Path.home() / "Downloads" / "social_exports" / "look_pass" / "out"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="claude-sonnet (claude code)")
    ap.add_argument("--dir", default=str(OUT))
    ap.add_argument("--frames", action="store_true", help="looks came from video frames: also set node.frames_at")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])

    rows, bad = {}, 0
    for f in sorted(Path(args.dir).glob("*.jsonl")):
        for ln in f.read_text().splitlines():
            if not ln.strip():
                continue
            try:
                d = json.loads(ln)
            except json.JSONDecodeError:
                bad += 1
                continue
            look = " ".join((d.get("look") or "").split())
            if not look:
                continue
            style = [s.strip().lower().replace(" ", "-") for s in (d.get("style") or []) if s and s.strip()]
            if style:
                look += " Style: " + ", ".join(style[:6]) + "."
            rows[int(d["node_id"])] = look[:600]
    print(f"{len(rows)} looks to load ({bad} unreadable lines)")
    if args.dry_run:
        for k in list(rows)[:3]:
            print(k, rows[k])
        return
    for i, (nid, look) in enumerate(rows.items(), 1):
        upd = {"look": look, "look_source": args.source, "look_at": "now()", "embedding": None}
        if args.frames:
            upd["frames_at"] = "now()"
        sb.table("node").update(upd).eq("id", nid).execute()
        if i % 100 == 0:
            print(f"  {i}/{len(rows)}")
    print(f"Done. {len(rows)} looks saved; run embed_nodes.py to index them.")


if __name__ == "__main__":
    main()
