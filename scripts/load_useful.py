#!/usr/bin/env python3
"""
load_useful.py: write clean titles and "useful for" lines into node.clean_title / node.useful_for.

Reads ~/Downloads/social_exports/useful_pass/out/*.jsonl, one object per line:
  {"node_id": 123, "clean_title": "...", "useful_for": "..."}
The original node.title is never touched. Clears the embedding so the next
embed_nodes.py run includes the new text. The 2026-12-10 backfill was written by
Claude Haiku sub-agents in Claude Code.

  .venv/bin/python scripts/load_useful.py [--dry-run]
"""
import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
OUT = Path.home() / "Downloads" / "social_exports" / "useful_pass" / "out"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(OUT))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])

    rows = {}
    for f in sorted(Path(args.dir).glob("*.jsonl")):
        for ln in f.read_text().splitlines():
            if ln.strip():
                d = json.loads(ln)
                t = " ".join((d.get("clean_title") or "").split())[:160]
                u = " ".join((d.get("useful_for") or "").split())[:240]
                if t:
                    rows[int(d["node_id"])] = (t, None if u.lower().startswith("unclear") else u)
    print(f"{len(rows)} saves to update")
    if args.dry_run:
        return
    for i, (nid, (t, u)) in enumerate(rows.items(), 1):
        sb.table("node").update({"clean_title": t, "useful_for": u, "embedding": None}).eq("id", nid).execute()
        if i % 200 == 0:
            print(f"  {i}/{len(rows)}")
    print(f"Done. {len(rows)} saves updated; run embed_nodes.py to index them.")


if __name__ == "__main__":
    main()
