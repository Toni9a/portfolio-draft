# Portfolio — Current State

**Last updated:** 2026-12-09 · **Branch:** `main` · Newest dated section first; each section says when it was verified.

Everything marked ✅ below was verified on this date directly against the Supabase project (`dmlwcrbjetpgqacblvqp`), the deployed edge-function list, the GitHub Actions tab and the working copy. Claims carried over from the previous version without re-checking are marked *(carried forward)*.

Companion doc: `system_atlas.md` (repo root) — the same system from the Layer 1 / pipeline side, with verification queries. This doc is the Layer 2 / site-and-repo view. Don't duplicate between them. **Every script in `scripts/`, what it does, when it runs, and the common run orders (new X bookmarks, new IG/TikTok export) are in `system_atlas.md` §4 "Scripts".**


## 2026-12-07: Refine, an MDR-style sorting screen (local page, backend live) ✅

`/refine` (`refine/index.html`, live at toniesan.com/refine since 2026-12-09). Styled after the Severance MDR terminal (no Lumon branding). One save at a time: find the twitching numbers, open the file, drop it into **albums** (existing folders), **feelings** (new `refine_feeling` list, add more on the page) and/or **projects** (project and venture nodes), and optionally talk over it (live transcript in Chrome plus the audio).
- **Piles:** Unfiled (saves in catch-all folders: TikTok saves, Instagram saves, Instagram see more), Dropped (the 271 `triaged_out` TikToks), All. Never the Instagram self-chat.
- **Backend:** migration `20261207000100_refine.sql` (tables `refine_feeling`, `refinement`; private bucket `refine-audio`; service-role functions `refine_queue`, `refine_bins`, `refine_apply`) and edge function `tonidex-refine` (signed-in user only). Both applied/deployed.
- **What a choice does:** every pick is a `refinement` row (with the transcript and audio path). Album: moves the save out of its catch-all folder. Project: edge save → project, `rel = 'refined_into'`, `origin = 'refine'`. Any pick on a dropped TikTok sets `video_route = 'pending'`, so the next `watch_videos.py` run watches it and it syncs into the graph. Undo (U) puts everything back.
- **Re-embedding:** `embed_nodes.py` now prefixes "Toni's take" (picks and what was said) to the embedded text. `embed_nodes.py --refined` re-embeds nodes refined since their last embedding (not yet in the weekly workflow).
- **For this tab (default on each file):** suggestions from keyword rules on the save and on Toni's note (London venue → Places to go, piano → Timikeys, food, art, flowers, running), the folders of the save's nearest filed neighbours, projects close in meaning, and feelings given to similar saves. Typing or talking re-ranks it; a note of 3+ words is embedded (one Gemini embedding call) and blended in. Migration `20261207000200_refine_suggest.sql`: `refine_album` (Toni-made albums, seeded "Places to go") and `refine_suggest(inbox_id, note_vec)`.
- **Keeps your place:** the current video, the ← history and the next few are saved in this browser (`localStorage` `refine-state`); → also adds the save to the **LATER** pile (`refine-later`), which you can work through later. Restoring uses the `items` action / `refine_items(ids)`. **When editing the page, bump `const BUILD`:** open pages check every 30 s and reload themselves (at once if idle, otherwise when you move on), landing on the same video.
- **Phone (2026-12-09):** the same page works as an iPhone home-screen app (`refine/manifest.webmanifest`, `refine/icons/`, Apple meta tags). Under 760px wide: the file stays open, swipe left = later / right = back, a bottom bar has ← SKIP UNDO LATER REFINE, bins scroll sideways, TikToks open in the TikTok app, and Return only closes the keyboard. iOS may refuse live speech-to-text in home-screen mode; the audio still records and saves. Desktop is unchanged. Live at toniesan.com/refine: open it in Safari, Share, Add to Home Screen.
- **Machine read box** on each file: when it was tagged, themes, concepts, tags, or "not in the graph" for dropped TikToks.
- **TikTok** blocks its embeds in this browser, so TikToks open in a side window (W) that follows each new file. Instagram embeds play inline.

## 2026-11-24: new projects, case studies and card thumbnails ✅

Source notes: `content/project_updates/2026-11_update.md` (Codex interview plus Claude follow-ups; local, not committed).
- **New case studies** (`content/work/<slug>.md` + `index.json` entries 9–13, media in `content/work/media/<slug>/`): `fit-with-faith` (creator credited as "Fitwithfaith", no TikTok link), `local-florist` (LB Flowers, Northampton, described as "a local florist"; V1/V2 side by side plus a V2 walk-in video built from the site's own scroll frames), `northants-fridge` (links northants-fridge.vercel.app), `tonidex` (Map search, Visuals, Algorithm Interests/Data screenshots), `christyhome` (replaces the ChristyHome card via `CASE_REPLACE`; names and a face blurred; no Vercel link; thermostat and tariff cards left out).
- **New cards** in `content/butterfly/src/index.src.html`: Fuel Log, Adizero price tracker (no link: the ChatGPT Sites page needs a login), Half-marathon loading-week posters (Toni's and Kajol's, Kajol's exported from Canva).
- **Card thumbnails:** `.card-thumb` (16:10, top-aligned) on every case-study card (`case_card()` uses `CASE_THUMB`, else the first image) and on the new src cards (images in `content/work/media/cards/`). Older hand-written cards still have none.
- **Small tools:** the brother calendar section now covers the weekly poster (Stats.fm, Google Calendar, verse, photos), described with made-up data.
- **MSc date:** already correct (July 2025); nothing to change.

## 2026-11-18: Tonidex "Algorithm" view ✅

Third mode at toniesan.com/tonidex (Map / Visuals / **Algorithm**, hash `#m=algo`), with two tabs (remembered in localStorage `tonidex-algo-tab`):
- **Interests** (default): top interests across all saves (with the source mix), "rising lately" (a concept's share of the last 60 days of saves divided by its share overall), top concepts per source plus the family split, and what the platforms think (Meta ad categories, TikTok search words, IG hashtags and accounts, "show less" hashtags).
- **Data**: the stats and charts listed below.
- **Data:** service-role-only SQL function `tonidex_algo_data()` (migration `20261118000100_tonidex_algo_data.sql`). It pre-aggregates the latest snapshot per platform/kind, converts UTC to Europe/London, and returns about 80 KB. It's served by `tonidex-map?view=algo` (edge function v2, same signed-in check). Read only.
- **Sections:**
  - stat tiles: watched / kept / liked / shared / searched / IG not-interested;
  - TikTok watched per week, with liked / shared / searched small multiples on the same weeks (likes export starts Mar 2026, shares May 2026);
  - weekday × hour heatmap;
  - TikTok searches: recurring words, a filterable list, a "kept" count of matching saved items, and click-through to meaning search;
  - "What I keep": family share per source (X / TikTok / Instagram / Telegram / Mine) and top concepts per source, click-through to the concept panel;
  - Instagram: ad interest categories (device/network ones dimmed), hashtags and accounts watched, not-interested by year, and hidden hashtags.
- **Aesth in Visuals (2026-11-18):** new `scripts/fetch_covers.py --folder Aesth` pulled covers for all 23 Instagram Aesth saves into R2 and `tag_images.py` tagged and captioned them. They are now in Visuals. They're R2-only, so the colour swatches can't measure them (R2 has no CORS). Use the same script for any other visual folder.
- **Also:** Instagram is now its own source toggle ("IG"). Social saves were falling under "Mine".

## 2026-11-17/18: Instagram and TikTok saves ingested, watched and in the graph ✅

Spec (local only, git-excluded via `.git/info/exclude`): `social_ingest/social_ingest_spec_2026-11-15.md`. Source exports live in `~/Downloads/social_exports/` and must never be committed.

- **What went in:** 1,141 social rows in `inbox`. Sources: `instagram_save` (saved posts, with collection = `folder`), `instagram_selfchat` (notes/links Toni sent to themself; only thread `toni_560975108639336`, never open any other thread), `instagram_seemore`, and `tiktok_save` (87 videos from the 5 favourites collections, with collection name = `folder`, plus unfiled favourites from 2025 onwards, `folder = 'TikTok saves'`). Feed/algorithm data (98,609 rows: see-more, not-interested, searches, ad interest categories, minus personal categories) went into the new **`algo_snapshot`** table instead. It is signal, not knowledge, and is never synced to `node`. Advertiser lists, login history and anything personal were not loaded.
- **Scripts (all in `scripts/`):**
  - `ingest_social.py --dry-run | --apply [--skip-algo]` parses the exports and writes `inbox` and `algo_snapshot`. Re-runs are safe: upsert on `url`, plus the partial unique index `inbox_social_source_item_unique` on `(source, source_item_id)` for URL-less self-chat notes.
  - `watch_videos.py --run [--source] [--folder "a,b"] [--limit N] [--max-spend-usd X] [--plan-only]` is the video pass. yt-dlp fetches metadata and native subtitles (with Chrome cookies for login walls and 403s, 3–8 s random pacing). It then picks a route and calls Gemini 3.8 Flash only where needed, writing back `inbox.video_route`, `video_notes` (jsonb: caption, creator, duration, transcript, wpm, notes, cost_usd …), `full_text`, `title`, `author_handle` and `media_urls`. It must run on the Mac (home IP); TikTok blocks datacentre IPs, so it is **not** in the weekly GitHub Action. Other modes: `--ytdlp-only` (Phase 0), `--reroute-cached` and `--cost-test`.
  - `sync_captures.py` holds back rows whose `video_route` is `pending` or `triaged_out`, and `unavailable` rows that have no text. It has `--source` / `--folder` filters.
- **Routes** (`inbox.video_route`, check constraint in migration `20261117000200`):
  - `pending`: waiting for the video pass.
  - `triaged_out`: an unfiled TikTok whose caption failed the Gemini caption check (batches of 50). Never synced.
  - `unavailable`: deleted, private, or a TikTok per-post region block ("Your IP address is blocked from accessing this post"; cookies don't help).
  - `caption_only`: a photo post, or a video over 10 minutes with no transcript.
  - `native_transcript`: platform subtitles. Free; also used for any video over 10 minutes that has subtitles, because there is **no Gemini on videos over 600 s**.
  - `caption_transcript_cover`: the Veo collection always takes this route. Visual folders take it too when there is a usable transcript (60 wpm or more). The cover image is tagged by `tag_images.py`.
  - `audio`: Gemini transcribes the audio. No transcript triggers this; if the result is `[music]` or `[no speech]`, the row escalates to `full_video`.
  - `full_video`: Gemini watches the video. Used for visual folders with no usable transcript, for transcripts under 60 wpm, and for tool demos (the caption names a tool and the transcript has an on-screen phrase).
- **Final counts:** native_transcript 254, full_video 211, triaged_out 271, audio 66, unavailable 66 (57 region-blocked + 9 deleted), caption_transcript_cover 33, caption_only 6, pending 3 (TikTok rate-limited at the end; Toni doesn't want them chased, so leave them). Graph: **2,173 nodes**, all captures tagged and embedded.
- **Cost:** video pass $0.92 in total (from `video_notes.cost_usd`; prices assumed to be $0.75/M in and $3.75/M out). Tagging and embedding are extra and were not measured. The Gemini key belongs to Google Cloud project "Gemini Project" (`gen-lang-client-0611644707`).
- **Known leftovers:** 9 deleted unfiled TikToks became URL-only nodes with no text before the sync rule was added. They were left in place (never delete without asking). The duplicate twitter inbox row `1878371232560857557` (same tweet under two URL forms) was left alone on purpose.
- **Also on 2026-11-17:** 30 new X bookmarks were imported from `~/Downloads/social_exports/x_bookmarks/xarchive_2026-11-17.json` (`seed_from_xarchive.py --file …`; the dry run now shows the truly new count per folder) and run through sync, tag, image-tag and embed. **`archive_media.py` was not run**, so 26 of their images (plus 2 that 404) were missing from Tonidex Visuals; run it after every X import (see `system_atlas.md` gotcha 5b).
- **Commits:** `9c2af7c`, `6edaab3` and `086d8a8` on `main` (pushed). Toni's local edit to `.github/workflows/tag-and-embed.yml` (adds a `sync_portfolio` step) is deliberately uncommitted; leave it.

## 2026-10-23: new X bookmarks imported ✅

- Fresh xarchive export (`data/bookmarks/xarchive_tonzownz_2026-10-23.json`, git-ignored): 2,114 bookmarks, 1,005 in folders. xarchive now lives at `~/xarchive` (copied from the Codex folder); if export says "could not discover query ID", open x.com/i/bookmarks and a folder first, or `git pull` + reload.
- **`seed_from_xarchive.py` default fixed:** with no `--folder` it now takes every foldered bookmark (it was `{"cool news"}` only, despite older notes saying otherwise).
- Result: 53 new X rows (1,016 total), all in the graph, tagged and embedded; 40/42 images archived to R2 and captioned.

## 2026-10-22: Tonidex Visuals, a mood board of every saved image ✅

- **Map | Visuals** switch at the top of `/tonidex`. Visuals is a tile wall (CSS-grid masonry, images fade in as you scroll) of the ~711 image bookmarks, with folder chips, 11 colour swatches, sort (Mixed shuffle, By colour rainbow, Newest), word search over Gemini captions/tags, Enter for meaning search. Clicking a tile opens a lightbox: big image, caption, tweet text, palette (tap to filter by that colour), tags (tap to search), open original, show on the map, and 12 "more like this" ranked in the browser by caption/tag tf-idf + colour overlap. ← → step through.
- **Colours** are measured in the browser from Twitter's 240px copy (pbs.twimg.com allows CORS) and cached per browser in localStorage (`tonidex-colors-v1`). R2-only images (~20) can't be measured (no CORS on the bucket) so never match a colour filter.
- **`embed_nodes.py`** now includes `image_caption` in the text it embeds; `--reembed-images` redoes the ~746 captioned images once (not yet run).
- **`tonidex_similar(p_id, p_limit)`** SQL function exists (service role only, migration `20261022000100`) but the page doesn't use it yet; it becomes useful after `--reembed-images` or image embeddings.
- Tested on real data in Toni's Chrome on localhost: blue filter → 83 images.

## 2026-10-15: Tonidex, the visual map of the second brain (local, ready to push) ✅

- **`tonidex.html`** (repo root, served at `/tonidex`, `noindex`). One canvas, no build step. Four levels, modelled on the TikTok taxonomy map Toni shared: **01 Family** (Intelligence, Building, Craft, Business, as big circles) → **02 Door** (11 chips) → **03 Concept** (top 110 concepts with 4+ examples, each with a generated pictogram) → **04 Examples** (images, plus "ideas" as serif text cards and optional "work" project chips).
- **Two layouts:** Tree (top-down, paper) and Constellation (radial, families in the middle). Keys `1`/`2`, `F` fits, `/` searches, `Esc` clears. Click a family or door to light its paths in the family colour; click a concept for the dark "01 / 02 / 03 / 04 · n recorded examples" card, with its examples gathered into a cluster. Click an example for a side drawer (image, text, doors, concepts, Gemini tags, link to the original, connected items). Folder filter (e.g. MJ aesthetic), layer toggles, Paper/Ink theme. Search: typing filters instantly; Enter or "meaning" uses the existing `semantic-search` function.
- **Concept → door links** are worked out on the page from co-occurrence (solid line to the main door, dashed to others), because most visual concepts are `cross_door`.
- **Data:** new SQL function `tonidex_map_data()` (migration `20261014231153_tonidex_map_data`, service role only, anon and authenticated revoked) and new edge function **`tonidex-map`** (source in `supabase/functions/tonidex-map/`). It requires a signed-in user (anon key → 401, checked) and adds a 1-hour presigned R2 URL per image. The page loads Twitter's `name=small` copy first and falls back to R2. Checked live from the signed-in admin: 817 items (711 images, 42 ideas, 64 work), ~0.75 s.
- **Private:** the page asks for the admin sign-in (same Supabase session as `/admin`, so it opens straight away if you're signed in there). The admin nav has a "Tonidex ↗" link.
- **No new tagging needed:** 748 captures were already image-tagged; nothing was written to the database.
- **Image captions (later, 2026-10-15):** `tag_images.py` always asked Gemini for a one-line caption but only printed it. New `node.image_caption` / `image_caption_source` columns (migration `20261015000100_node_image_caption`). **458 captions recovered** from the logs of the 1 Sep GitHub Actions run (attempts 1–4; the run was restarted 4 times, so GitHub's run list only shows the 32 s final attempt), all matched by image URL, `image_caption_source = 'gha-log-2026-09-01'`. The 18–19 Aug (232) and 28 Sep (40) Mac runs only printed to Terminal, so those are gone. `tag_images.py` now saves the caption, and `--missing-captions` fills the rest without touching tags. Tonidex shows the caption in the drawer and tooltip, and search matches it.


## 2026-10-05 (later): the butterfly homepage, blog backgrounds and case studies go live (ready to push) ✅

- **`index.html` and `blog.html` are now generated.** Edit the originals in `content/butterfly/src/` (`index.src.html`, `blog.src.html`), then run `python3 content/butterfly/build_butterfly_page.py` (local previews: `index-butterfly.html`, `blog-butterfly.html`) and `python3 content/butterfly/publish.py` (writes `index.html` and `blog.html` with absolute asset paths, `/blog` and `/work/<slug>` links, no preview badge). Never hand-edit `index.html` / `blog.html` again.
- **Live features:** hydrangea hero with butterflies; Ink / Paper / Kraft background switch for visitors (bottom-left, remembered per browser); live work-map nav tiles; composing/connecting orb loader and transitions; case-study cards; grid arrows; clickable interests; rewritten About; Neural Gazetteer card linked to the published paper. The "Why a hydrangea" section is off for now (copy kept as `STORY` in the build script).
- **Case studies published:** `work.html` + `content/work/` (8 case studies incl. Cornerstore), "local draft" labels removed, `/work/:slug` rewrite added to `vercel.json`. `work.html` is built from `content/butterfly/src/blog.src.html` by `content/work/build_work_page.py`. Grandma TV still has one placeholder image box.
- **Kept out of git:** `content/work/screenshots-to-add/` (incl. Toni's old sketches), `content/work/video-src/`, `content/about-extra.json` (`.gitignore`); `about.html` and the two preview pages (`.git/info/exclude`).

## 2026-10-05: preview nav, loaders and About rewrite (local) ✅

- **Nav tiles** (`index-butterfly.html`): order is work · blog (heart, middle) · about (i, beside Resumé), each with a small word underneath. The work tile is a live map of the 5 hats (one column per hat, fills as you scroll); the heart beats, the i glows, off dots muted.
- **Loaders and transitions** (`content/butterfly/orb.js`): a "composing" ring while the homepage or blog loads, a "connecting" sphere when moving between pages (heart, blog Home, case-study cards). Both pages are generated by `build_butterfly_page.py`.
- **About rewritten** around "I solve problems by building things" (Toni's framing: mechanical engineering, software and product design, joined up with AI), drawing on his own interview answers (`applicationZZ/interview-prep/toni-verbatim-answers.md`, never committed). Adds a three-point "how I work" strip; Cranfield/Aston moved to a quiet line at the bottom of the sidebar; hero muted line no longer leads with Cranfield. Copy lives in `ABOUT_BIO` in the build script.

## 2026-10-01 (afternoon): Cornerstore case study, interests, About tidy ✅

- **Cornerstore case study** (local, `work.html#cornerstore`): `content/work/cornerstore.md` + an `index.json` entry + 6 images in `content/work/media/cornerstore/`, taken from `~/Desktop/CornerStr/Corner storex.pptx` (LiDAR/Polycam scan, Blender layout, count manager, Check Data, paper count sheet, Corner.OS concept). Code lives in `~/further-digital-twin-corner-store` (not a git repo). Built with Google AI Studio and Google Antigravity (Toni, 2026-10-01). On the preview homepage the old "Cornerstore" card is now this case-study card.
- **That project's README** was AI Studio boilerplate; replaced with a real one (what each part does, how to run it). The original is kept as `README.aistudio.md`.
- **Graph:** 2 new `project_qna_sessions` rows for `cornerstockv2` (tools used; a `[meta]` row pointing at the code, slides and case study), each with an `answer` node (1269, 1270) and a `qna_join` `about` edge to repo node 910. Not yet embedded; the weekly job picks them up.
- **Preview homepage (`index-butterfly.html`):** the About "Blog / Coming soon" box is gone. Interest tags are buttons: click one to see related project cards (scrolls to and flashes the card, or opens the case study) and related blog posts (read live with the public anon key, matched by keyword). Keyword lists are `KEYS` in the build script; nothing is written yet for most interests, and the panel says so.

## 2026-10-01: butterfly homepage preview (local) ✅

- **Local only, not published.** `index-butterfly.html` + `content/butterfly/` are in `.git/info/exclude`. `index.html` is untouched.
- **How it works:** `content/butterfly/build_butterfly_page.py` generates `index-butterfly.html` from `index.html`, swapping the rotated flower card for the Codex transition hydrangea and adding the 5-sprite butterfly flock from `ANIMATION-HANDOFF.md` (Codex butterfly study). Hat links and natural scrolling recolour the flock and settle it around the nearest project grid; hovering a card draws a butterfly behind it; the flock fades out past `#work` and while a modal is open. Re-run the script after editing `index.html`. Details in `content/butterfly/README.md`.
- **Assets:** converted to webp (hydrangea 281 KB, sprite 108 KB) in `content/butterfly/assets/`.
- **Revised same day:** butterflies fade in and out on their own cycles; in the work sections only two are out, drifting behind see-through (blurred) project cards; Ink/Paper background toggle bottom-left (dark paper texture from `content/butterfly/make_paper.py`). Hero art is now an alpha cut-out (the blend-mode version clipped butterflies in Safari), and butterflies fly out from under the petal edge. Third background option, Kraft: cardboard plus a scrolling layer of pencil/chalk sketches (`content/butterfly/make_kraft.py`). Later: `blog-butterfly.html` (blog with the same backgrounds), hover labels on the E/i/heart tiles, cut-out hat portraits, and a "Why a hydrangea" section above the footer. Then: arrows on the project grids, and the 7 case studies as case-study cards in their hats (linking to `work.html#slug`; The Full Week replaces Healthcoach + Halfmara), preview build only.

## 2026-10-01: overnight scaffolding ✅

- **Case studies (local, `work.html`):** your screenshots are in. Lending images are cropped to remove the client's branding and first name. PaceTune shows the shipped Messages view, with the cassette/rings/track-list/run-tour cards labelled as unshipped explorations. One placeholder left: Grandma TV cards photo/video. The Birmingham City Council mention on the Avalon card stays (decided 2026-10-01).
- **Semantic search cap fixed.** `match_nodes()` now raises `hnsw.ef_search` per call (`set_config`, since function-level SET is refused on this project). Checked: 300 asked → 300 returned (was 40), and a node's nearest match is still itself. Migration `20261001020528_match_nodes_raise_ef_search`.
- **Migrations written back.** Every migration in the remote history now has a file in `supabase/migrations/` (19 added, including `telegram_query_bot_support` and the RLS `WITH CHECK` fix). The 2026-08-13 capture backfill is recorded as `supabase/reference/capture_nodes_backfill_2026-08-13.sql` (not a migration). See `supabase/MIGRATIONS_NOTES.md`: 8 older local files use different version numbers from the remote ones.
- **`sync_portfolio.py` scheduled.** Added to `tag-and-embed.yml` before embedding (uncommitted). The script itself was fine; the JSON hasn't changed since 2026-08-13, so the graph matches it (74 = 74). The real gap is that the JSON lacks newer work: no Avalon role, and none of the case-study projects.
- **Apple post title** fixed in the database: "Apple's September Event: Highlights *Beyond the iPhone Duo*" (slug unchanged). The next `sync_posts.py` run updates its node.
- **MSc line** was already correct on `index.html` ("Distinction, July 2025"); TODO item was stale.
- **Deleted (Toni confirmed):** the test draft `da88cf93…` (its node 1116 and one `post_media` row went with it; the image file in storage was left), the orphan capture node 825 ("/start", inbox row `49ea0331…` long gone), `drafts-lab.html` and `_to_delete/`. 8 posts remain.
- **Claims layer drafted:** `claims_draft_2026-10-01.md` (repo root), 22 claims with sources and an evidenced/stated marker, plus a proposed `claim` table (not applied).
- **Skills and timeline scaffold:** `about.html` (local, git-excluded) renders the 11 skill clusters (filter by family, click to see skills and linked projects) and the full timeline from the JSON, plus `content/about-extra.json` for missing items (the Avalon role).

## 2026-09-29: case-study pages built locally (option B) ✅

- **Local only, not published.** `work.html` + `content/work/` are listed in `.git/info/exclude`, so they can't be committed by accident. No database reads or writes.
- **How it works:** `content/work/build_work_page.py` generates `work.html` from `blog.html`, keeping the editorial styles, header, footer and `assets/blog/editorial.js`, and swapping the data layer for `content/work/index.json` + one markdown file per case study (same editorial conventions as posts). Re-run it after editing `blog.html`. Test with `python3 -m http.server 8010`, then open `/work.html` and `/work.html#<slug>`.
- **Media:** `index.json` media kinds are `image`, `video` and `placeholder` (a dashed "asset to add" box). Real assets are in: Thorne & Hale demo dashboards (fictional data, bottom strip cropped), 3 Kingsmead posters, one gallery calendar (made for his brother; cleared to show), and the Full Week video.
- **Full Week video:** `content/work/media/the-full-week/backend-25s.mp4`, 9:16, 25 s, silent. Source and render steps are in `content/work/video-src/`.
- **Graph:** 5 more Q&A rows (10K Steps works; partners stay generic; Full Week data sources, iOS app, naming).
- **To publish later:** add a `/work/:slug` rewrite to `vercel.json`, remove the "local draft" labels, swap placeholders for screenshots, and link from the new homepage.

## 2026-09-28 (evening): non-GitHub projects interviewed and in the graph ✅

- **Evidence checked** on the Mac for 7 projects from `portfolio_context_from_gpt.md`. Corrections to that doc: Thorne & Hale and Northgate are stand-ins for real paid clients (anonymise both; Toni's decision); lending has 8 skills, not 4; The Full Week is the `halfmara` repo; PaceTune had no card on `index.html`.
- **Graph:** 5 new project nodes with a new `source_table='case_study'` (`thorne-hale`, `charity-toolkit`, `lending-assistant`, `grandma-tv`, `automation-collection`). 27 answered `project_qna_sessions` rows across those 5 plus `halfmara` and `pacetune`, each with an `answer` node and a `qna_join` `about` edge (to the case_study node, or repo nodes 923/925). Naming, visuals and leave-out decisions are `[meta]` rows, which `public-project-data` filters out. Not yet embedded; the weekly `embed_nodes.py` run picks them up.
- **Drafts:** `case_studies_draft_2026-09-28.md` (repo root): 7 case studies, no invented metrics. It lists the assets still to collect and one conflict: the Avalon card on `index.html` names Birmingham City Council, but Toni chose to keep charity partners generic.

## 2026-09-28 (later): captures flow into the graph again ✅

- **Cause.** Capture nodes only ever came from a one-off SQL backfill on 2026-08-13 (run alongside the `vocabulary_and_graph_spine` migration, which itself only creates tables). No script created them, so the 100 inbox rows added since 2026-08-14 (66 X bookmarks, 20 Telegram links, 10 voice notes, 4 thoughts) never reached the graph, tagging, embedding or Tonidexbot.
- **`scripts/sync_captures.py`** (new, untracked). Creates a `kind='capture'`, `source_table='inbox'` node for every inbox row without one. Same projection as the backfill, checked against all 902 backfilled nodes: `title` = `inbox.title`, else the first 120 chars of `full_text`; `body` = `full_text`; `url` = `inbox.url`; `occurred_at` = `source_created_at`, else `captured_at`. Nodes have no image fields: `tag_images.py` reads `media_urls` from the inbox row. Insert-only, upserts with `ignore_duplicates` on `(source_table, source_id)`, so re-runs are safe. `--dry-run` supported. Never deletes; nodes whose inbox row is gone are reported only.
- **Workflow:** `tag-and-embed.yml` now runs `sync_captures.py` first, before `tag_captures.py` (uncommitted, along with `sync_captures.py` and the three model changes).
- **Backfill run:** the 100 nodes were inserted (ids 1127–1226) with the same projection in SQL through the Supabase MCP, because neither the cloud shell nor the Mac's sandboxed shell can reach Supabase or Gemini (§7.9 in the atlas). Missing count checked afterwards: **0**. 1,003 capture nodes, 1,226 nodes in total.
- **`sync_post_edges()` run:** 6 edges added. All 7 posts with a `[[voice:]]` token now have their `from_voice_note` edge (7 in total), plus 12 `started_from` and 2 `discusses`.
- **Tagged and embedded ✅** (run on the Mac, 2026-09-28): all 100 new nodes text-tagged on `gemini-3.8-flash` (263 tag links, 222 concept links); the 40 with media went through the visual pass (37 tagged, 3 images unfetchable); all 100 embedded. Checked in the database afterwards: missing 0, unembedded 0, untagged captures 1 (the old one the tagger has nothing to tag in). The ~900 older captures keep their 3.5-flash-lite tags on purpose.
- **One orphan node:** capture node for inbox `49ea0331-9ae8-4730-942a-c7751dcd3d01`, whose inbox row was deleted. Left in place.
- **Drift not synced:** the script only inserts. One backfilled node (a TikTok link whose inbox `full_text` later grew from 32 to ~2,000 chars) still carries the old text.
- **Models:** the three Python taggers now default to `gemini-3.8-flash` (tag_captures was on 3.5-flash-lite, the others on 3.7-flash). Confirmed working on the 2026-09-28 backfill run.
- **Housekeeping:** a `git status` from the sandboxed shell left an empty `.git/index.lock` it couldn't remove. Moved to `_to_delete/git-index.lock.stale-2026-09-28` so git works; safe to delete.

## 2026-09-28: blog posts published, linked into the graph, functions locked down ✅

- **Six new posts published** from blog-candidate voice notes (agents, Apple event, Stripe/OpenRouter, personal superintelligence, Dyson CameraJet, shortification), plus Foldables. All 8 published posts are in the graph (`kind='post'`, real `/blog/<slug>` URL), embedded and tagged.
- **Post links are now real graph edges.** New SQL function `sync_post_edges()` (migration `20260928000001`) turns each post's links into `edge` rows with `origin='post_links'`: `started_from` (post → take, from `commentary_ids`), `discusses` (post → project, from `related_project_ids`), `from_voice_note` (post → capture, from `[[voice:]]` tokens). Idempotent; `sync_posts.py` calls it at the end of every run, so links set or removed in the admin follow on the next sync. Before this, those links only lived as arrays on `published_posts`.
- **Takes linked** by hand after reading them (similarity alone ranks the same few takes top for every post): GEO and Stripe → the Reddit/GEO take; Foldables and Apple → the Meta Muse take; Agents → the custom-MCPs take; Superintelligence → the Private Cloud Compute take. Projects deliberately left mostly empty: the suggestions were ~0.63 matches to unrelated uni projects.
- **Security gap closed.** `retag-item`, `semantic-search`, `answer-question`, `presign-media` and `backfill-voice-audio` now require a signed-in user or the service role key (checked: anon key → 401 on all five; signed-in admin calls work). `answer-question` also accepts an `x-shortcut-key` header for the iOS Shortcut; the key is `SHORTCUT_KEY` in `.env` and only its SHA-256 is stored, in `public.function_keys` (migration `20260928000002`). The Shortcut in `scripts/ios_shortcut_guide.md` was never built, so nothing uses the header yet.
- **Admin:** Run check now shows the real error (e.g. Gemini spend cap) instead of "non-2xx". `admin-post-media` accepts article links as image addresses (uses the page's share image; `resolve_image` action).
- **GEO post slug** is now `why-geo-will-rely-on-human-influencers`; `/blog/untitled-mtdm8gna` redirects (vercel.json).
- **`drafts-lab.html`** (repo root, untracked, local only): the one-off page used to lay out the voice-note drafts: Gemini shape and cutouts, found images and links, an editor like the admin's, "Make it a draft". Its work lives in the browser's IndexedDB. Kept for now; delete when no longer useful, never commit it.

## 2026-09-23: the blog rebuild (pushed, live) ✅

Commit `6d8121d`, plus `7a692b0` for the `/blog/<slug>` rewrite. Full detail is in `blog_editorial_rebuild_2026-09-23.md` (repo root).

- **Public blog** (`blog.html`): the Codex editorial layout from `SITE-HANDOFF.md`, with a serif title, opening paper note, numbered sections, pull quote, margin cutouts, "Sources & sparks" and the particle hydrangea footer. Posts live at `/blog/<slug>`. Under each article there is a reader zone: a collapsed voice note (1× / 1.5× / 2×), comments that need your approval before they appear, a mailing-list sign-up, "Also check this out" and links to X, LinkedIn and GitHub.
- **Shared renderer** (`assets/blog/editorial.js`): the admin preview is the real page, loaded in an iframe. Posts are still plain markdown with a few conventions: `> ` opening note, `## [LABEL] Heading`, `>> ` pull quote, `[[cutout:id]]`, `[[image:id]]` and `[[voice:id]]`.
- **Admin Blog tab**:
  - Drafts are only created once they have real content (the same rule as `sync_posts.py`), then autosave. Live posts wait for "Update live post".
  - Tabs:
    - Write: links, images from a URL, sources & sparks.
    - Shape: a verbatim Gemini pass, with the transcript kept in `transcript_md` and a sentence-by-sentence comparison.
    - Images: Gemini cutouts with the three prototype cutouts as style references, green background keyed out to a transparent PNG, moved beside any section.
    - Links & graph: graph status, plus the closest projects and takes.
    - Details: slug, date and tags.
  - A publish check blocks em dashes and images without alt text.
  - The 💬 Readers panel approves comments and lists sign-ups.
- **Supabase**:
  - Edge functions: `blog-studio` and `public-post-media` are new. `blog-link-check`, `admin-post-media` and `public-voice-presign` are updated.
  - Migrations: editorial fields, `transcript_md` hidden from the public key, `match_nodes_by_kind`, `blog_subscribers` and `blog_comments`. All are in `supabase/migrations/20260923*`.
- **Security fix**: `blog-studio`, `blog-link-check` and `admin-post-media` now require a signed-in user. `verify_jwt` alone accepts the public anon key.
- **Published GEO post**: now carries the Codex article and its three cutouts. The original text is kept in `transcript_md`.

---

## What changed since the last version

The 2026-08-12 version of this file is substantially out of date. Corrections:

| It said | Actually ✅ |
|---|---|
| 4 hats, 19 project cards | **5 hats, 54 cards** — `feat/contracting-hat` was merged (PRs #1 and #2) and pushed |
| `blog.html` is a "coming soon" placeholder | **Blog is live**, rebuilt 2026-09-23 in the editorial layout (see above) |
| `published_posts` is empty | **3 rows**: 1 published (GEO), 2 drafts with real content. The 13 empty drafts were deleted on 2026-09-22, and the new editor cannot create more |
| 460 captures untagged | **1** — the backlog was cleared, and tagging now runs weekly in CI |
| Admin has 6 tabs | **6 tabs, different set** — Explore, Tagging, Pics, Pending, Q&A, Blog |
| Nothing from the PRD has been built | Still true of the *Astro rebuild*, but the brain, blog and a live-data prototype now exist |
| "In the Lab" ideas are not surfaced | **Most are now on the site** — see the remaining gaps below |

---

## Layer 2 — the site

### Live now ✅

| File | State |
|---|---|
| `index.html` | 1,561 lines, single static file. Five hats: contracting, thinking, artisting, engineering, marketing. 54 project cards. **Zero live database calls** — every card's copy, quote and link is typed into `data-note` / `data-link` attributes by hand |
| `blog.html` | Editorial layout, rendered by `assets/blog/editorial.js`. Index and article views, `/blog/<slug>` through the `vercel.json` rewrite, images via `public-post-media`, voice via `public-voice-presign`, comments and sign-ups through the anon key (insert only) |
| `admin.html` | About 2,900 lines, single file, no build step. Tabs: Repos, Q&A, Digest, Pending, Explore, Pics, Tagging, Blog. Blog has a full-screen editor with a live preview and the 💬 Readers panel |

Design system: background `#030303` · Space Grotesk 300/400/500/700 · hat colours contracting `#A78BFA` · thinking `#C4956A` · artisting `#6EE7B7` · engineering `#5BB8FF` · marketing `#FBBF24`.

### Built but never wired up: the "connected" prototype ✅

**This is the most important undocumented thing in the repo.** The long-standing "the site can't read the database" problem is further along than any doc says.

- **`connected/index.html`** — 84 KB, dated 2026-08-25, **untracked in git**. It is `index.html` (same five hats, same 54 cards) *plus* a live data layer: it calls `functions/v1/public-project-data`.
- **`public-project-data`** — a deployed, ACTIVE edge function (`verify_jwt: false`, created ~2026-08-26). `GET ?project_id=<slug>` returns that project's answered Q&A rows plus its GitHub repo metadata. It uses the service-role key server-side so the browser never gets direct access to `project_qna_sessions` or `github_sync_cache`, both of which are RLS-locked to `authenticated`. It filters out `[meta]` Q&A rows (internal curation answers) and never returns `raw_data`.

So the read path from site → database exists, is deployed, and has a working front-end prototype. It has simply never replaced `index.html`. **Deciding whether to promote `connected/index.html` to the live site is the single highest-leverage open decision in this project.**

Before promoting it: it was built 2026-08-25, so check it against the current `index.html` for any card edits made since, and confirm `public-project-data` still returns what the page expects.

### Stale content on the live site

| Item | Site says | Should be |
|---|---|---|
| MSc status | "Distinction, September 2025" | Completed — graduated July 2025 |

---

## Layer 1 — the brain (summary)

Full detail and verification queries in `system_atlas.md` (repo root). Current shape ✅:

| | |
|---|---|
| `inbox` | 997 rows — 963 from X bookmarks, 34 from Telegram, across 24 folders |
| `node` | 1,116 — 903 captures, 96 Q&A answers, 74 portfolio entries, 29 repos, 12 commentary, 2 posts/drafts |
| Embedded | 1,116 of 1,116 |
| Captures untagged | 1 |
| Concepts | 251 · doors 12 · domains 13 · tags 2,254 · edges 128 |
| Links | 2,787 concept · 1,890 door · 587 domain · 3,935 tag |
| Q&A | 96 answered, **78 still unanswered** |

Tagging and embedding run weekly in GitHub Actions (Mondays 06:00 UTC). Four runs so far, all green; the job currently finds nothing to do because the backlog is clear. It resumes real work when new captures arrive — which for bookmarks means running the Chrome extension export.

### Knowledge-graph design *(carried forward — still accurate)*

The four sources share one shape, so a single query answers "what else connects to this". The original tables were not changed; nodes are a projection on top of them.

**Doors replaced skill clusters.** `product_engineering` became `design_engineering` and covers mechanical, hardware, robotics and 3D printing only, never web. `creative_media` and `creative_tech` are separate, because one is making media and the other is building creative software. `product_management` and `entrepreneurship` are new doors. Families: Intelligence, Building, Craft, Business.

**Domains are a second axis.** Discipline says what skill was used; domain says what world the work was in. This exists because several tagging answers tried to put an industry into the discipline field. Events and weddings is the largest domain by a distance, covering seven projects.

**Concepts have three tiers.** Technical concepts came from the portfolio JSON. Topic concepts were added afterwards, because the bookmarks are about what Toni is interested in and the JSON only described what he had built with — so drones, AR, wearables and AI-and-jobs had nowhere to go. Entities are freeform, and the Promote panel in the admin turns a recurring one into a real concept in one click.

**Privacy.** Every table has RLS on. The graph tables have no anonymous policy and `anon` grants are revoked, so they're blocked twice. `published_posts` keeps its public read policy, which is correct for the blog. Since 2026-08-29 every auth-only policy also carries an explicit `WITH CHECK` — without it, anyone holding the public anon key could write.

**Model notes.** `text-embedding-004` is retired and 404s. `gemini-embedding-2` returns one blended vector when handed a list, so `embed_nodes.py` checks the count it gets back and drops to one call per item rather than assigning a wrong vector. `generate_digest.py` and `generate_questions.py` are still on the retired `google.generativeai` SDK; `tag_posts.py` needs the current `google-genai` SDK instead.

---

## New since 2026-09-21: the query bot ✅

A **second Telegram bot** now exists — `telegram-query` — for *querying* the second brain rather than capturing into it. Not mentioned in any other doc.

- Source: `supabase/functions/telegram-query/index.ts`, 30 KB, dated 2026-09-21 — **untracked in git**
- Deployed and ACTIVE as `telegram-query`, version 1, `verify_jwt: false`
- Auth: `X-Telegram-Bot-Api-Secret-Token` header plus a whitelist on the sender's Telegram user ID, both checked before touching the database
- Its own secrets: `TG_QUERY_BOT_TOKEN`, `TG_QUERY_WEBHOOK_SECRET`; shares `TELEGRAM_ALLOWED_USER_ID`, `GEMINI_API_KEY`, `R2_*`, `SUPABASE_*`
- Serves cards from the graph with semantic search (`match_nodes`), tag search, folder counts and related concepts, with R2 images presigned in-function
- Live-tested end to end on 2026-09-22: text and photo replies, folder inference from misheard voice terms, related-tag chips. Working.

All six database helpers from migration `telegram_query_bot_support` are confirmed present and working (an earlier version of this doc said two were missing — that was wrong, verified directly against `information_schema` on 2026-09-22, not carried forward):

| Helper | Confirmed | Called by the bot |
|---|---|---|
| `bot_tag_search` | ✅ | 3× |
| `bot_cards` | ✅ | 3× |
| `bot_folder_counts` | ✅ | 2× |
| `bot_related_concepts` | ✅ | 2× |
| `bot_node_card` (view) | ✅ | 2× |
| `bot_query_session` (table) | ✅ — has 1 live row from real use | 4× |

---

## New since 2026-09-22: captures/drafts/commentary all tag on their own now ✅

The tagging pipeline now covers everything that gets written, not just published posts:

- **`sync_posts.py`** — widened from published-only to any post/draft with real content (a non-placeholder title or ≥20 chars of body). Draft nodes get `kind='draft'` and no `url` (nothing to link to yet); published ones get `kind='post'` and their real `/blog/{slug}` url. Editing a synced post clears its embedding **and** `tagged_at`, and deletes its gemini-origin doors/domains/concepts/tags, so the next tagging run redoes it instead of leaving stale tags next to new content. `topic_tags` links are now fully reconciled each run (added and removed), not just added.
  - **Bug found and fixed 2026-09-22:** the first version selected a non-existent `node_tag.id` column when reconciling `topic_tags` links (the real PK is the composite `(node_id, tag_id)`) — crashed the whole run on the first node processed, before it ever reached the new draft. Fixed; reran clean.
- **`sync_commentary.py`** — new. Pushes `commentary` (the takes you write on a capture or a digest item) into the graph as their own nodes, `kind='commentary'`, so a thought is searchable the moment you write it, whether or not it ever becomes a post. Title is synthesised from the take's first line, since commentary has no title field. URL is set to the originating capture's URL when the take is about exactly one inbox item, left null for digest takes clustering several.
- **`tag_posts.py`** — generalised with `--source {published_posts,commentary}` instead of being hardcoded to posts, so one tagger now covers both. Default model bumped from `gemini-3.5-flash-lite` (copied from `tag_captures.py`'s default without checking) to `gemini-3.7-flash`, matching `tag_images.py`. Your one published post was tagged once under the old default before this fix — cosmetic only, rerun with `--retag` if you want it redone.
- **Workflow (`tag-and-embed.yml`)** now runs, in order: `sync_captures.py` (added 2026-09-28) → `tag_captures.py` → `tag_images.py` → `sync_posts.py` → `tag_posts.py --all` → `sync_commentary.py` → `tag_posts.py --source commentary --all` → `embed_nodes.py`. **Still uncommitted — see below.**
- Result as of 2026-09-22: 12/12 commentary rows and 2/2 post/draft rows in the graph, all tagged, all embedded. Full node counts below are current.

**Update 2026-09-23:** `related_project_ids` and `commentary_ids` can now be set from the editor (Links & graph). Suggestions come from `blog-link-check` through `match_nodes_by_kind`, and you confirm each one.

**Resolved 2026-09-23:** `da88cf93…` was reworked in place as the test draft, now titled "When Generative Engines Need *Human Influencers*".

**Resolved 2026-09-28:** `tag_captures.py`, `tag_images.py` and `tag_posts.py` all default to `gemini-3.8-flash` now (was 3.5-flash-lite / 3.7-flash). Edge functions stay on the `gemini-flash-latest` alias.

---

## Uncommitted and untracked work in the repo

As of `7a692b0`, the blog work, `sync_posts.py`, `tag_posts.py`, `sync_commentary.py`, the workflow change and the `telegram-query` source are all committed. Still untracked, and deliberately left out:

| Path | What it is |
|---|---|
| `connected/` | the live-data site prototype, still unpromoted |
| `Toni-Avalon-Summary.md`, `toni-avalon-contextnew.md` | Avalon engagement context |
| `assetsforsite/*.jpg/png` | new portraits and a white contracting hat |
| `_to_delete/` | scratch, including `codex-cutouts/`, which is safe to delete |
| `assetsforsite/portdesign [Auto-saved].pptx` | modified by PowerPoint autosave |

**Migrations:** the 2026-09-23 migrations are in `supabase/migrations/20260923*`. The earlier RLS `WITH CHECK` fix and `telegram_query_bot_support` were applied straight to the database and are still not written back, so the repo still can't rebuild the whole schema.

---|---|
| `.github/workflows/tag-and-embed.yml` | adds two steps between the visual tagging pass and embedding: `sync_posts.py`, then `tag_posts.py --all`. **Not pushed, so the live weekly job does not run them** |
| `.gitignore` | adds `applicationZZ/` — job-search material, correctly kept out of a repo with a public remote |

**Untracked:**

| Path | What it is |
|---|---|
| `scripts/sync_posts.py` | 2026-09-22, revised same day. Pushes posts AND real-content drafts into the graph — see "captures/drafts/commentary" section above for the full current behaviour. The `node_tag.id` bug is fixed |
| `scripts/tag_posts.py` | 2026-09-22, revised same day. Now `--source`-generalised for both `published_posts` and `commentary`; default model is `gemini-3.7-flash` |
| `scripts/sync_commentary.py` | 2026-09-22, new. Pushes `commentary` takes into the graph — see above |
| `supabase/functions/telegram-query/` | the query bot above — deployed, but its source is untracked |
| `connected/` | the live-data site prototype above |
| `Toni-Avalon-Summary.md`, `toni-avalon-contextnew.md` | Avalon engagement context |
| `assetsforsite/*.jpg/png` | new portraits and a white contracting hat |
| `_to_delete/` | scratch |

**Also worth knowing:** `supabase/migrations/` contains only the three original August files. The RLS `WITH CHECK` fix and `telegram_query_bot_support` were applied straight to the database and never written back as migration files, so the repo cannot rebuild the current schema.

---

## What the JSON still has that the site doesn't

Most of the previous version's gap list has closed — the five-hat rebuild surfaced the idea-stage work. Verified still missing from `index.html` ✅:

| ID | Title |
|---|---|
| `plantain_detector` | Plantain Ripeness Detector (Meta glasses) |
| `cranfield_predictive` | Predictive Maintenance — Aircraft Engines |
| `cranfield_networks` | Aviation Network Analysis (NetworkX) |

Skill clusters are still not surfaced at all — eight clusters with full skill lists and project cross-links sit in the JSON, and the PRD calls for them as interactive nodes. The experience timeline is still partial: the JSON holds nine roles.

`sync_portfolio.py` has not been run since **2026-08-13**, so the graph's copy of the portfolio predates the five-hat rebuild. It is not part of any schedule.

---

## A category of work that is in none of this

`toni_esan_portfolio_unfin.json` only covers code projects. A large body of work — ChatGPT Work workflow suites, reusable skills, document packs, Apple Shortcuts, native apps, demo environments and training material — is in neither the JSON, the graph, nor the site. It is inventoried in `portfolio_context_from_gpt.md` (repo root), which is currently its only structured record, along with an editorial brief for writing it up and an evidence map of source paths.

---

## Still to do

Moved to `TODO.md` (repo root) on 2026-09-28, so there is one to-do list for both layers. This file only records what exists and how it works.

---

## Related docs

| Doc | For |
|---|---|
| `TODO.md` (repo root) | Everything still to do, both layers |
| `system_atlas.md` (repo root) | Layer 1 pipeline, verification queries, gotchas |
| `portfolio_context_from_gpt.md` (repo root) | inventory of non-GitHub work + writing brief |
| `admin_drafts_rebuild_brief.md` (repo root) | 2026-09-22 handoff brief for reworking the admin Blog/drafts UI around the tagging pipeline (now done) |
| `blog_editorial_rebuild_2026-09-23.md` (repo root) | what the blog rebuild changed, in detail |
| `toni_esan_portfolio_platform_prd.md` | the Astro rebuild spec — still unbuilt |
| `second_brain_architecture.md` (repo root) | earlier graph write-up |

**Note on paths:** every doc reference in this file is now a real, verified path as of 2026-09-22. Earlier versions pointed at a `claude/` subfolder that never existed on disk (`claude/system_atlas.md`, `claude/architecture.md`, etc.) — everything actually lives at the repo root. If a future edit adds a doc reference, verify the path exists before writing it in.
