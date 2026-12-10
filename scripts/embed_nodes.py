"""
embed_nodes.py
──────────────
Generates embeddings for rows in the `node` table that do not have one yet.

Uses gemini-embedding-2 at 768 dimensions, which is what the `embedding` column
expects. The model returns 3072 by default and normalises properly when you ask
for fewer, so 768 is a real setting rather than a truncation.

Text only. It does not look at the images attached to a bookmark. The model can
do images, but that is a separate pass and costs per image.

Safe to re-run. It only touches rows where embedding IS NULL, so if it stops part
way through you can just run it again.

  python scripts/embed_nodes.py --limit 20     # try a small batch first
  python scripts/embed_nodes.py                # everything left
  python scripts/embed_nodes.py --refined      # redo saves Toni refined since their last embedding

Refine (2026-12-07): what Toni said and picked on /refine (the `refinement`
table: albums, feelings, projects, voice transcript) is added to the text, so
his own read of a save shapes where it sits in meaning search.

Needs the current SDK, not the retired one:
    pip install google-genai
"""

import argparse
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client, Client
from google import genai
from google.genai import types

load_dotenv(Path(__file__).parent.parent / ".env")

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

MODEL = os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2")
DIMS = 768              # must match the vector(768) column
PAGE = 200              # rows fetched from Supabase at a time
BATCH = 25              # items per embedding call
MAX_CHARS = 8000

DIM, RESET, RED = "\033[2m", "\033[0m", "\033[31m"


def colour_words(c: dict | None) -> str:
    """node.colors (measure_images.py) as words: 'Colours: mostly blue, some white; dark overall.'"""
    if not c or not c.get("s"):
        return ""
    ranked = sorted(c["s"].items(), key=lambda kv: -kv[1])
    main = [k for k, v in ranked if v >= .25]
    some = [k for k, v in ranked if .1 <= v < .25]
    if not main:
        main = [ranked[0][0]]
    l = c.get("l") or 0
    tone = "dark overall" if l < .35 else "light overall" if l > .7 else "mid-tone"
    out = "Colours: mostly " + ", ".join(main)
    if some:
        out += ", some " + ", ".join(some)
    return out + f"; {tone}."


def text_for(row: dict) -> str:
    """What gets embedded. Kind and title first, then the body, capped."""
    # image_caption (what the picture shows), look (how it looks: palette, type, texture, layout, mood)
    # and measured colours make image saves findable by subject AND by look.
    parts = [row.get("kind") or "", row.get("clean_title") or "", row.get("title") or "",
             f"Useful for: {row['useful_for']}" if row.get("useful_for") else "",
             row.get("image_caption") or "",
             f"Look: {row['look']}" if row.get("look") else "", colour_words(row.get("colors")),
             row.get("body") or ""]
    return "\n".join(p for p in parts if p).strip()[:MAX_CHARS]


def refine_notes(sb: Client, node_ids: list[int]) -> dict[int, str]:
    """Toni's own read of each save, from /refine. Skips are ignored."""
    out: dict[int, list[str]] = {}
    for i in range(0, len(node_ids), 200):
        rows = (sb.table("refinement").select("node_id, target_type, target_label, transcript")
                .in_("node_id", node_ids[i:i + 200]).neq("target_type", "skip").order("id").execute().data)
        for r in rows:
            bits = out.setdefault(r["node_id"], [])
            if r.get("target_label"):
                bits.append(f"{r['target_type']}: {r['target_label']}")
            if r.get("transcript"):
                bits.append(f"Toni said: {r['transcript']}")
    return {k: "Toni's take. " + "; ".join(v) for k, v in out.items() if v}


def with_notes(rows: list[dict], notes: dict[int, str]) -> list[str]:
    texts = []
    for r in rows:
        base, note = text_for(r), notes.get(r["id"], "")
        texts.append((note + "\n" + base)[:MAX_CHARS] if note else base)
    return texts


def refined_ids(sb: Client) -> list[int]:
    """Nodes with a refinement newer than their embedding."""
    latest: dict[int, str] = {}
    off = 0
    while True:
        page = (sb.table("refinement").select("node_id, created_at").not_.is_("node_id", "null")
                .neq("target_type", "skip").order("id").range(off, off + 999).execute().data)
        for r in page:
            latest[r["node_id"]] = max(latest.get(r["node_id"], ""), r["created_at"])
        off += 1000
        if len(page) < 1000:
            break
    ids = list(latest)
    stale = []
    for i in range(0, len(ids), 200):
        for n in sb.table("node").select("id, embedded_at").in_("id", ids[i:i + 200]).execute().data:
            if not n.get("embedded_at") or n["embedded_at"] < latest[n["id"]]:
                stale.append(n["id"])
    return stale


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="stop after this many rows")
    ap.add_argument("--reembed-images", action="store_true",
                    help="clear and redo embeddings for image nodes (caption, look, colours), so the picture counts")
    ap.add_argument("--refined", action="store_true",
                    help="re-embed nodes refined on /refine since their last embedding (keeps the old vector until the new one lands)")
    args = ap.parse_args()

    sb: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    client = genai.Client(api_key=GEMINI_API_KEY)
    cfg = types.EmbedContentConfig(
        output_dimensionality=DIMS,
        task_type="SEMANTIC_SIMILARITY",
    )

    if args.reembed_images:
        ids, off = [], 0
        while True:
            page = (sb.table("node").select("id")
                    .or_("image_caption.not.is.null,look.not.is.null,colors.not.is.null")
                    .order("id").range(off, off + 999).execute().data)
            ids += [r["id"] for r in page]; off += 1000
            if len(page) < 1000:
                break
        for i in range(0, len(ids), 200):
            sb.table("node").update({"embedding": None}).in_("id", ids[i:i + 200]).execute()
        print(f"Cleared {len(ids)} image embeddings so they are redone with their captions.")

    if args.refined:
        ids = refined_ids(sb)
        print(f"{len(ids)} refined nodes to re-embed.")
        for i in range(0, len(ids), BATCH):
            if args.limit is not None and i >= args.limit:
                break
            rows = sb.table("node").select("id, kind, title, body, image_caption, look, colors, clean_title, useful_for").in_("id", ids[i:i + BATCH]).execute().data
            notes = refine_notes(sb, [r["id"] for r in rows])
            for r, text in zip(rows, with_notes(rows, notes)):
                resp = client.models.embed_content(model=MODEL, contents=[text], config=cfg)
                vec = resp.embeddings[0].values
                if len(vec) != DIMS:
                    print(f"{RED}node {r['id']}: {len(vec)} dims, skipped{RESET}")
                    continue
                sb.table("node").update({"embedding": vec, "embedded_at": "now()"}).eq("id", r["id"]).execute()
            print(f"{DIM}  {min(i + BATCH, len(ids))}/{len(ids)} re-embedded{RESET}")
        print("Done.")
        return

    total = sb.table("node").select("id", count="exact", head=True) \
        .is_("embedding", "null").execute().count or 0
    print(f"{total} rows need an embedding. Using {MODEL} at {DIMS} dimensions.\n")

    done, failed = 0, 0
    batch_size = BATCH
    while True:
        rows = (sb.table("node").select("id, kind, title, body, image_caption, look, colors, clean_title, useful_for")
                .is_("embedding", "null").limit(PAGE).execute().data)
        if not rows:
            break

        # Anything with no text at all gets stamped so it stops coming back.
        blank = [r["id"] for r in rows if not text_for(r)]
        if blank:
            for nid in blank:
                sb.table("node").update({"embedded_at": "now()"}).eq("id", nid).execute()
            rows = [r for r in rows if text_for(r)]

        notes = refine_notes(sb, [r["id"] for r in rows])
        i = 0
        while i < len(rows):
            if args.limit is not None and done >= args.limit:
                print(f"\nStopped at the limit of {args.limit}.")
                return

            batch = rows[i:i + batch_size]
            try:
                resp = client.models.embed_content(
                    model=MODEL,
                    contents=with_notes(batch, notes),
                    config=cfg,
                )
                vectors = [e.values for e in resp.embeddings]
            except Exception as e:
                failed += len(batch)
                print(f"{RED}batch failed: {e}{RESET}")
                if failed > 100:
                    print("Too many failures. Stopping so you can look at it.")
                    return
                i += len(batch)
                time.sleep(3)
                continue

            # A list of strings can come back as ONE blended vector covering all of
            # them rather than one vector each. Assigning that to the first row
            # would be silently wrong, so drop to one per call and retry the same
            # items rather than guessing.
            if len(vectors) != len(batch):
                if batch_size > 1:
                    print(f"{RED}Sent {len(batch)} items, got {len(vectors)} vectors. "
                          f"Switching to one per call.{RESET}")
                    batch_size = 1
                    continue
                print(f"{RED}Expected 1 vector, got {len(vectors)}. Stopping.{RESET}")
                return

            i += len(batch)
            for row, vector in zip(batch, vectors):
                if len(vector) != DIMS:
                    failed += 1
                    print(f"{RED}node {row['id']} came back with {len(vector)} dims, "
                          f"expected {DIMS}. Skipped.{RESET}")
                    continue
                sb.table("node").update(
                    {"embedding": vector, "embedded_at": "now()"}
                ).eq("id", row["id"]).execute()
                done += 1

            print(f"{DIM}  {done}/{total} embedded{RESET}")
            time.sleep(0.2)

    print(f"\nDone. {done} embedded, {failed} failed.")


if __name__ == "__main__":
    main()
