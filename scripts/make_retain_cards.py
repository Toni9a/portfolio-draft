#!/usr/bin/env python3
"""
make_retain_cards.py — writes Retain quiz cards for saved items
(brief: social_ingest/retain_and_daily_picks_brief_2026-11-18.md)

Which items: inbox rows in the Ai/learning folder, plus any row with inbox.retain = true
(the capture bot's 🧠 Retain button, once built). Rows that already have cards are skipped,
and so are rows with too little real text (aesthetic-only posts).

For each item Gemini writes 3 to 6 cards from the transcript / notes / text: a mix of
multiple choice (quick facts) and recall (ideas, explanations), each with the source quote
it's built on. The Toni Daily bot (supabase/functions/telegram-daily) asks them at 7pm.

    python scripts/make_retain_cards.py --plan-only        # which items, est. cost, no Gemini
    python scripts/make_retain_cards.py --limit 2          # try two items
    python scripts/make_retain_cards.py --max-spend-usd 0.25
"""
import argparse
import json
import os
import random
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MODEL = os.environ.get("GEMINI_RETAIN_MODEL", os.environ.get("GEMINI_TAGGING_MODEL", "gemini-3.8-flash"))
PRICE_IN_PER_M = float(os.environ.get("GEMINI_PRICE_IN_PER_M", "0.75"))
PRICE_OUT_PER_M = float(os.environ.get("GEMINI_PRICE_OUT_PER_M", "3.75"))  # incl. thinking
MAX_SOURCE_CHARS = 24_000   # a long transcript gets cut here; cards come from the first ~20 minutes
MIN_SOURCE_CHARS = 200      # less than this isn't enough to quiz on
EST_OUT_TOKENS = 1_500      # per item, for --plan-only

PROMPT = """You write spaced-repetition flashcards so Toni keeps the useful knowledge from a video or post he saved.

First ask: what in this source is worth Toni knowing in three months? A technique he could use, how something works,
a mental model, a framework, a tip, or a genuinely notable fact about the world. Write cards ONLY for that.

Rules:
- Test the transferable idea, not the story. NEVER ask about the speaker's personal anecdote details: which tool
  they happened to use, how much work they claim they did, what their team did, their numbers about themselves.
  Bad: "Which AI tool did the speaker use to build his club's system?" / "How much work did he claim to do?"
  Good: "How can you get 20 resized versions of one design out of Photoshop automatically?" (answer: label layers
  clearly, ask Claude for a JSX script listing the sizes, run it via File > Scripts)
- A question must make sense and be answerable by someone who understood the idea, without remembering the video.
  No "in the video", "the speaker", "the creator".
- Fewer and better: {n} cards at most, fewer is fine. If the source is mostly someone's story or a demo of their
  setup, look for the ONE reusable idea underneath it (a pattern, approach or principle Toni could apply himself)
  and write a single card on that. Return {{"cards": []}} only for hype, news with nothing lasting, a joke or vibes.
- Mostly "recall": an open question answerable in one or two sentences, with a model answer.
  Use "mcq" only for a crisp fact or term worth knowing: 3 or 4 short options (under 60 characters), exactly one
  right, wrong ones plausible, no "all of the above".
- Only use what's in the source. Never add outside knowledge.
- source_quote: the exact sentence(s) from the source the card is built on, under 300 characters.
- context (once per source): 4 to 10 words saying what the video is about, so Toni can place it,
  e.g. "running a football club's whole back office on Claude".

Return ONLY JSON:
{{"context": "...", "cards": [
  {{"kind": "mcq", "question": "...", "options": ["...", "...", "..."], "correct_index": 0, "answer": "the right option, restated", "source_quote": "..."}},
  {{"kind": "recall", "question": "...", "answer": "...", "source_quote": "..."}}
]}}

TITLE: {title}
CREATOR: {creator}

SOURCE:
{source}
"""


def source_text(r: dict) -> str:
    """Transcript + notes + caption + text, best first, de-duplicated and capped."""
    vn = r.get("video_notes") or {}
    parts = []
    for label, val in (("Transcript", vn.get("transcript")), ("Notes", vn.get("notes")),
                       ("Caption", vn.get("caption")), ("Text", r.get("full_text"))):
        if isinstance(val, (list, dict)):
            val = json.dumps(val, ensure_ascii=False)
        val = (val or "").strip()
        if val and not any(val in p for p in parts):
            parts.append(f"{label}:\n{val}")
    return "\n\n".join(parts)[:MAX_SOURCE_CHARS]


def cards_wanted(chars: int) -> int:
    return 2 if chars < 2_000 else 3 if chars < 6_000 else 4


def valid(c: dict) -> bool:
    if c.get("kind") == "mcq":
        opts = c.get("options")
        return (isinstance(opts, list) and 3 <= len(opts) <= 4 and all(isinstance(o, str) and o for o in opts)
                and isinstance(c.get("correct_index"), int) and 0 <= c["correct_index"] < len(opts)
                and bool(c.get("question")))
    return c.get("kind") == "recall" and bool(c.get("question")) and bool(c.get("answer"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan-only", action="store_true", help="list items and estimated cost; no Gemini, no writes")
    ap.add_argument("--limit", type=int, help="at most this many items")
    ap.add_argument("--max-spend-usd", type=float, default=0.50, help="stop once estimated spend passes this")
    args = ap.parse_args()

    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    cols = "id, title, full_text, author_handle, video_notes, folder, retain"
    rows = (sb.table("inbox").select(cols).eq("folder", "Ai/learning").execute().data
            + sb.table("inbox").select(cols).eq("retain", True).execute().data)
    rows = list({r["id"]: r for r in rows}.values())

    done = {c["inbox_id"] for c in sb.table("retain_card").select("inbox_id").execute().data}
    nodes = {n["source_id"]: n["id"] for n in
             sb.table("node").select("id, source_id").eq("source_table", "inbox")
             .in_("source_id", [r["id"] for r in rows] or ["-"]).execute().data}

    todo, thin = [], 0
    for r in rows:
        if r["id"] in done:
            continue
        src = source_text(r)
        if len(src) < MIN_SOURCE_CHARS:
            thin += 1
            continue
        todo.append((r, src))
    if args.limit:
        todo = todo[: args.limit]

    est = sum(len(s) / 4 + 400 for _, s in todo) / 1e6 * PRICE_IN_PER_M + len(todo) * EST_OUT_TOKENS / 1e6 * PRICE_OUT_PER_M
    print(f"{len(rows)} Retain items · {len(done & {r['id'] for r in rows})} already have cards · "
          f"{thin} too thin · {len(todo)} to do")
    print(f"model {MODEL} · estimated cost ${est:.3f}")
    if args.plan_only:
        for r, s in todo:
            print(f"  {len(s):>6} chars  {(r.get('title') or '')[:70]}")
        return
    if not todo:
        return

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    cfg = types.GenerateContentConfig(temperature=0.3, response_mime_type="application/json")
    spent, made = 0.0, 0
    for r, src in todo:
        if spent >= args.max_spend_usd:
            print(f"Stopping: spend ${spent:.3f} reached --max-spend-usd {args.max_spend_usd}")
            break
        title = (r.get("title") or "")[:200]
        prompt = PROMPT.format(n=cards_wanted(len(src)), title=title,
                               creator=(r.get("video_notes") or {}).get("creator") or r.get("author_handle") or "", source=src)
        try:
            reply = client.models.generate_content(model=MODEL, contents=prompt, config=cfg)
            u = reply.usage_metadata
            tin = u.prompt_token_count or 0
            tout = (u.candidates_token_count or 0) + (getattr(u, "thoughts_token_count", 0) or 0)
            spent += tin / 1e6 * PRICE_IN_PER_M + tout / 1e6 * PRICE_OUT_PER_M
            out = json.loads(reply.text)
            cards = [c for c in out.get("cards", []) if valid(c)]
            context = str(out.get("context") or "").strip()[:120] or None
        except Exception as e:  # one bad item shouldn't stop the run
            print(f"  ✗ {title[:60]}: {e}", file=sys.stderr)
            continue
        if not cards:
            print(f"  – {title[:60]}: nothing worth quizzing")
            continue
        for c in cards:  # Gemini nearly always puts the right option first
            if c["kind"] == "mcq":
                right = c["options"][c["correct_index"]]
                random.shuffle(c["options"])
                c["correct_index"] = c["options"].index(right)
        sb.table("retain_card").insert([{
            "inbox_id": r["id"],
            "node_id": nodes.get(r["id"]),
            "kind": c["kind"],
            "question": c["question"].strip(),
            "answer": (c.get("answer") or (c["options"][c["correct_index"]] if c["kind"] == "mcq" else "")).strip(),
            "options": c.get("options") if c["kind"] == "mcq" else None,
            "correct_index": c.get("correct_index") if c["kind"] == "mcq" else None,
            "source_quote": (c.get("source_quote") or "")[:500] or None,
            "context": context,
            "model": MODEL,
        } for c in cards]).execute()
        made += len(cards)
        print(f"  ✓ {len(cards)} cards · {title[:60]}")
    print(f"Done. {made} cards made · spent ~${spent:.3f}")


if __name__ == "__main__":
    main()
