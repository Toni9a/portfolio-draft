#!/usr/bin/env python3
"""
upload_video_covers.py: give every framed video save a stored cover image.

Takes one frame per video from video_frames.py (the 33% frame, else the first),
uploads it to R2 as <platform>/<inbox_id>/cover.jpg, appends that key to
inbox.stored_media, and stamps node.image_tagged_model = 'video-frame' so the
video shows in Tonidex Visuals and the MCP can show it. The look itself comes
from the frame look pass (node.look), so no Gemini image tagging is needed.
Skips saves that already have a stored image. Safe to re-run.

  .venv/bin/python scripts/upload_video_covers.py [--dry-run]
"""
import argparse
import json
import os
import re
from pathlib import Path

import boto3
from dotenv import load_dotenv
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
LOOK = Path.home() / "Downloads" / "social_exports" / "look_pass"
IMG = re.compile(r"\.(jpe?g|png|webp|gif)$", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    s3 = boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")
    bucket = os.environ.get("R2_BUCKET", "capture-media")

    vids = {}
    for ln in (LOOK / "videos.jsonl").read_text().splitlines():
        if ln.strip():
            d = json.loads(ln)
            vids[d["node_id"]] = d
    ids = list(vids)
    nodes = {}
    for i in range(0, len(ids), 200):
        for n in sb.table("node").select("id,source_id,image_tagged_model").in_("id", ids[i:i + 200]).execute().data:
            nodes[n["id"]] = n
    inbox_ids = [n["source_id"] for n in nodes.values()]
    inbox = {}
    for i in range(0, len(inbox_ids), 200):
        for r in sb.table("inbox").select("id,source,url,stored_media").in_("id", inbox_ids[i:i + 200]).execute().data:
            inbox[r["id"]] = r

    done = skipped = 0
    for nid, v in vids.items():
        n = nodes.get(nid)
        r = inbox.get((n or {}).get("source_id"))
        if not n or not r:
            continue
        stored = r.get("stored_media") or []
        if any(IMG.search(k or "") for k in stored):
            skipped += 1
            continue
        frames = [Path(f) for f in v["frames"] if Path(f).exists()]
        if not frames:
            continue
        frame = next((f for f in frames if f.name.endswith("_1.jpg")), frames[0])
        platform = "tiktok" if "tiktok.com/" in (r.get("url") or "") else "instagram"
        key = f"{platform}/{r['id']}/cover.jpg"
        if not args.dry_run:
            s3.put_object(Bucket=bucket, Key=key, Body=frame.read_bytes(), ContentType="image/jpeg")
            sb.table("inbox").update({"stored_media": stored + [key]}).eq("id", r["id"]).execute()
            upd = {"image_tagged_model": "video-frame", "image_tagged_at": "now()"} \
                if not n.get("image_tagged_model") else {}
            if upd:
                sb.table("node").update(upd).eq("id", nid).execute()
        done += 1
    print(f"{done} covers uploaded, {skipped} already had a stored image" + (" (dry run)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
