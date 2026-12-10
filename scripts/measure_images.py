#!/usr/bin/env python3
"""
measure_images.py: colours for every image save, plus local copies for a look pass.

For each graph node with an image (R2 copy via inbox.stored_media, else the first
image in inbox.media_urls) it:
  1. downloads it and keeps a 768px JPEG in ~/Downloads/social_exports/look_pass/images/<node_id>.jpg
  2. measures its colours the same way tonidex.html measure() does (28x28 sample,
     HSV buckets, dominant bucket, 4-colour palette, mean hue, mean lightness)
     and writes them to node.colors
  3. writes manifest.jsonl (node id, title, folder, caption, file) for the look pass

Usage (Mac, repo .venv):
  .venv/bin/python scripts/measure_images.py              # nodes with no colours yet
  .venv/bin/python scripts/measure_images.py --all        # redo every image node
  .venv/bin/python scripts/measure_images.py --dry-run    # download + measure, no writes
"""
import argparse
import colorsys
import io
import json
import math
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
import requests
from dotenv import load_dotenv
from PIL import Image
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
OUT = Path.home() / "Downloads" / "social_exports" / "look_pass"
HIDDEN_SOURCES = {"instagram_selfchat"}
IMG_EXT = re.compile(r"\.(jpe?g|png|webp|gif)(\?|$)", re.I)


def bucket_of(h, s, v):
    """Same buckets as tonidex.html bucketOf (h in degrees)."""
    if v < .18:
        return "black"
    if s < .16:
        return "white" if v > .82 else "grey"
    if h < 15 or h >= 345: return "red"
    if h < 42: return "orange"
    if h < 68: return "yellow"
    if h < 160: return "green"
    if h < 195: return "teal"
    if h < 255: return "blue"
    if h < 290: return "purple"
    return "pink"


def measure(im: Image.Image) -> dict:
    """Port of tonidex.html measure(): returns {s, d, p, h, l}."""
    px = list(im.convert("RGB").resize((28, 28), Image.BILINEAR).get_flattened_data())
    share, q = {}, {}
    hs = hc = tl = 0.0
    for r, g, b in px:
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        h *= 360
        k = bucket_of(h, s, v)
        share[k] = share.get(k, 0) + 1
        tl += v
        if s > .25 and v > .2:
            hs += h; hc += 1
        key = ((r >> 5) << 6) | ((g >> 5) << 3) | (b >> 5)
        e = q.setdefault(key, [0, 0, 0, 0])
        e[0] += r; e[1] += g; e[2] += b; e[3] += 1
    n = len(px)
    share = {k: round(c / n, 2) for k, c in share.items()}
    chroma = sorted(((k, v) for k, v in share.items() if k not in ("black", "white", "grey")),
                    key=lambda x: -x[1])
    dom = chroma[0][0] if chroma and chroma[0][1] >= .12 else max(share.items(), key=lambda x: x[1])[0]
    pal = []
    for e in sorted(q.values(), key=lambda e: -e[3]):
        c = (e[0] / e[3], e[1] / e[3], e[2] / e[3])
        if all(math.dist(o, c) > 48 for o in pal):
            pal.append(c)
        if len(pal) == 4:
            break
    return {"s": share, "d": dom, "p": ["#" + "".join(f"{round(v):02x}" for v in c) for c in pal],
            "h": round(hs / hc) if hc else -1, "l": round(tl / n, 2)}


def page(sb, table, select, **filters):
    out, start = [], 0
    while True:
        q = sb.table(table).select(select)
        for k, v in filters.items():
            q = getattr(q, k)(*v)
        rows = q.range(start, start + 999).execute().data
        out += rows
        if len(rows) < 1000:
            return out
        start += 1000


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="redo nodes that already have colours")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    s3 = boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")
    bucket = os.environ.get("R2_BUCKET", "capture-media")

    cards = page(sb, "bot_node_card", "node_id,kind,title,inbox_id,folder,image_key")
    inbox = {r["id"]: r for r in page(sb, "inbox", "id,source,media_urls")}
    nodes = {r["id"]: r for r in page(sb, "node", "id,colors,image_caption")}

    todo = []
    for c in cards:
        i = inbox.get(c.get("inbox_id") or "") or {}
        if i.get("source") in HIDDEN_SOURCES:
            continue
        urls = [u for u in (i.get("media_urls") or []) if u]
        url = next((u for u in urls if IMG_EXT.search(u)), urls[0] if urls else None)
        if not c.get("image_key") and not url:
            continue
        n = nodes.get(c["node_id"], {})
        if n.get("colors") and not args.all:   # video saves keep their 4-frame colours
            continue
        todo.append({**c, "url": url, "caption": n.get("image_caption")})
    todo.sort(key=lambda c: c["node_id"])
    if args.limit:
        todo = todo[:args.limit]
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    print(f"{len(todo)} image nodes to measure" + (" (dry run)" if args.dry_run else ""))

    def fetch(c):
        data = None
        if c.get("image_key"):
            try:
                data = s3.get_object(Bucket=bucket, Key=c["image_key"])["Body"].read()
            except Exception:
                data = None
        if not data and c.get("url"):
            try:
                r = requests.get(c["url"], timeout=20, headers={"User-Agent": "Mozilla/5.0"})
                if r.ok and r.headers.get("content-type", "").startswith("image"):
                    data = r.content
            except Exception:
                data = None
        if not data:
            return c, None, "unfetchable"
        try:
            im = Image.open(io.BytesIO(data))
            im.seek(0)
            im = im.convert("RGB")
        except Exception:
            return c, None, "not an image"
        cols = measure(im)
        im.thumbnail((768, 768))
        im.save(OUT / "images" / f"{c['node_id']}.jpg", "JPEG", quality=82)
        return c, cols, None

    ok, bad, manifest = 0, {}, []
    with ThreadPoolExecutor(args.workers) as ex:
        for i, (c, cols, err) in enumerate(ex.map(fetch, todo), 1):
            if err:
                bad[err] = bad.get(err, 0) + 1
                continue
            if not args.dry_run:
                sb.table("node").update({"colors": cols}).eq("id", c["node_id"]).execute()
            manifest.append({"node_id": c["node_id"], "title": (c.get("title") or "")[:200],
                             "folder": c.get("folder"), "caption": c.get("caption"),
                             "file": str(OUT / "images" / f"{c['node_id']}.jpg"), "colors": cols})
            ok += 1
            if i % 100 == 0:
                print(f"  {i}/{len(todo)}")

    # merge into the manifest (keep earlier entries for nodes not redone)
    mpath = OUT / "manifest.jsonl"
    old = {}
    if mpath.exists():
        for ln in mpath.read_text().splitlines():
            if ln.strip():
                d = json.loads(ln); old[d["node_id"]] = d
    for d in manifest:
        old[d["node_id"]] = d
    mpath.write_text("".join(json.dumps(d) + "\n" for d in sorted(old.values(), key=lambda d: d["node_id"])))
    print(f"Done. {ok} measured, skipped {bad or 'none'}. Manifest: {mpath} ({len(old)} images)")


if __name__ == "__main__":
    sys.exit(main())
