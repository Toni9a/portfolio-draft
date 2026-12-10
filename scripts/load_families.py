#!/usr/bin/env python3
"""
load_families.py: load style family definitions and assignments.

  ~/Downloads/social_exports/families/families.json   [{slug, label, description, examples}]
  ~/Downloads/social_exports/families/aout/*.jsonl    {"node_id": 123, "families": ["slug", ...]}
  ~/Downloads/social_exports/families/thin_out_*.jsonl {"node_id": 123, "family": "slug"}  (extra members, added on top)

Upserts style_family rows, then replaces each listed node's node_style_family rows
with the given families (origin = --origin). Nodes not listed are left alone.
The 2026-12-10 families and assignments were made by Claude sub-agents in Claude Code.

  .venv/bin/python scripts/load_families.py [--origin claude-haiku] [--dry-run]
"""
import argparse
import json
import os
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
DIR = Path.home() / "Downloads" / "social_exports" / "families"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origin", default="claude-haiku (claude code)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])

    fams = json.load(open(DIR / "families.json"))
    if not args.dry_run:
        sb.table("style_family").upsert([{"slug": f["slug"], "label": f["label"], "description": f["description"]}
                                         for f in fams], on_conflict="slug").execute()
    ids = {r["slug"]: r["id"] for r in sb.table("style_family").select("id,slug").execute().data}

    assign: dict[int, list[str]] = {}
    for f in sorted((DIR / "aout").glob("*.jsonl")):
        for ln in f.read_text().splitlines():
            if ln.strip():
                d = json.loads(ln)
                assign[int(d["node_id"])] = [s for s in d.get("families") or [] if s in ids][:2]
    first_pass = set(assign)
    # thin_out_*.jsonl: extra members found by a second (Sonnet) pass over thin families; kept on top
    extra = set()
    for f in sorted(DIR.glob("thin_out_*.jsonl")):
        for ln in f.read_text().splitlines():
            if ln.strip():
                d = json.loads(ln)
                if d.get("family") in ids:
                    extra.add((int(d["node_id"]), d["family"]))
    for n, slug in extra:
        if slug not in assign.setdefault(n, []):
            assign[n].append(slug)
    sizes = Counter(s for v in assign.values() for s in v)
    print(f"{len(assign)} saves, {sum(1 for v in assign.values() if v)} in a family")
    for slug, n in sizes.most_common():
        print(f"  {n:>4}  {slug}")
    if args.dry_run:
        return
    nodes = list(assign)
    for i in range(0, len(nodes), 200):
        sb.table("node_style_family").delete().in_("node_id", nodes[i:i + 200]).execute()
    rows = [{"node_id": n, "family_id": ids[s], "origin": args.origin} for n, v in assign.items() for s in v]
    for i in range(0, len(rows), 500):
        sb.table("node_style_family").insert(rows[i:i + 500]).execute()
    print(f"Done. {len(rows)} memberships saved.")


if __name__ == "__main__":
    main()
