#!/usr/bin/env python3
"""
video_frames.py: frames from every video save, for a look pass.

For each Instagram/TikTok video node with no look yet (hidden self-chat, dead and
pending rows skipped) it downloads the video (720p max, Mac home IP, 3-8 s pacing),
pulls 4 frames at 8/33/58/83% of the duration with ffmpeg, deletes the video, and:
  - keeps the frames in ~/Downloads/social_exports/look_pass/video_frames/<node_id>_<k>.jpg
  - measures colours over the 4 frames (same method as tonidex.html) into node.colors
  - appends to ~/Downloads/social_exports/look_pass/videos.jsonl for the look pass
Resumable: nodes whose frames already exist are skipped. Instagram and TikTok run
in two parallel lanes so one platform's pacing doesn't hold up the other.

  .venv/bin/python scripts/video_frames.py [--limit N] [--dry-run]
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image
from supabase import create_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure_images import measure, page  # noqa: E402
from watch_videos import download, row_item  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = Path.home() / "Downloads" / "social_exports" / "look_pass"
FRAMES = OUT / "video_frames"
SKIP_ROUTES = {"unavailable", "pending", "triaged_out"}
HIDDEN = {"instagram_selfchat"}
POINTS = (0.08, 0.33, 0.58, 0.83)
lock = threading.Lock()


def duration(path: Path) -> float:
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(path)], capture_output=True, text=True)
    try:
        return float(p.stdout.strip())
    except ValueError:
        return 0.0


def grab(path: Path, nid: int) -> list[Path]:
    d = duration(path) or 10.0
    out = []
    for k, f in enumerate(POINTS):
        dst = FRAMES / f"{nid}_{k}.jpg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{d * f:.2f}", "-i", str(path),
                        "-frames:v", "1", "-vf", "scale=512:-2", "-q:v", "4", str(dst)],
                       capture_output=True)
        if dst.exists() and dst.stat().st_size > 0:
            out.append(dst)
    return out


def montage(frames: list[Path]) -> Image.Image:
    ims = [Image.open(f).convert("RGB").resize((256, 256)) for f in frames]
    sheet = Image.new("RGB", (512, 512))
    for i, im in enumerate(ims[:4]):
        sheet.paste(im, ((i % 2) * 256, (i // 2) * 256))
    return sheet


def lane(name, items, sb, args, stats):
    rng = random.Random()
    for n, it in enumerate(items, 1):
        nid = it["node_id"]
        if n > 1:
            time.sleep(rng.uniform(3, 8))
        tmp = Path(tempfile.mkdtemp(prefix="vf_"))
        try:
            rec = row_item(it["row"])
            media = download(rec, tmp, False, "chrome")
            frames = grab(media, nid)
        except Exception as e:
            with lock:
                stats["failed"] += 1
                print(f"[{name} {n}/{len(items)}] node {nid} failed: {str(e)[:100]}")
            continue
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if not frames:
            with lock:
                stats["failed"] += 1
            continue
        cols = measure(montage(frames))
        with lock:
            if not args.dry_run and not it.get("colors"):
                sb.table("node").update({"colors": cols}).eq("id", nid).execute()
            with open(OUT / "videos.jsonl", "a") as f:
                f.write(json.dumps({"node_id": nid, "frames": [str(p) for p in frames],
                                    "saved_text": it["text"][:300], "folder": it["folder"],
                                    "palette_hex": cols["p"]}) + "\n")
            stats["ok"] += 1
            if n % 10 == 0 or n == len(items):
                print(f"[{name} {n}/{len(items)}] ok {stats['ok']} failed {stats['failed']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    FRAMES.mkdir(parents=True, exist_ok=True)

    inbox = {r["id"]: r for r in page(sb, "inbox", "id,source,folder,url,video_route,raw_data,title,full_text")}
    nodes = page(sb, "node", "id,source_id,source_table,look,colors,title",
                 eq=("source_table", "inbox"))
    todo = {"ig": [], "tt": []}
    for n in nodes:
        r = inbox.get(n["source_id"])
        if not r or r["source"] in HIDDEN or n.get("look") or not r.get("url"):
            continue
        if not r.get("video_route") or r["video_route"] in SKIP_ROUTES:
            continue
        if (FRAMES / f"{n['id']}_0.jpg").exists():
            continue
        key = "tt" if "tiktok.com/" in r["url"] else "ig" if "instagram.com/" in r["url"] else None
        if not key:
            continue
        todo[key].append({"node_id": n["id"], "row": r, "colors": n.get("colors"), "folder": r.get("folder"),
                          "text": n.get("title") or r.get("full_text") or ""})
    for k in todo:
        todo[k].sort(key=lambda x: x["node_id"])
        if args.limit:
            todo[k] = todo[k][:args.limit]
    print(f"Videos to frame: Instagram {len(todo['ig'])}, TikTok {len(todo['tt'])}")
    stats = {"ok": 0, "failed": 0}
    ts = [threading.Thread(target=lane, args=(k, v, sb, args, stats)) for k, v in todo.items() if v]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print(f"Done. {stats['ok']} videos framed, {stats['failed']} failed. Frames in {FRAMES}")


if __name__ == "__main__":
    main()
