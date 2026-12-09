import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";
import { AwsClient } from "npm:aws4fetch@1.0.20";

// ---------------------------------------------------------------------------
// tonidex-refine  (2026-12-07)
// Backend for /refine, the MDR-style sorting screen. Signed-in user only.
//   GET  ?view=bins                 albums, feelings, projects, progress
//   GET  ?view=queue&pile=unfiled   next saves to refine (unfiled|dropped|all)
//   POST {action:"save", inbox_id, picks:[{type,target,label}], transcript, audio_b64, audio_mime, session_id}
//   POST {action:"feeling", label, note}
//   POST {action:"undo", inbox_id}
//   POST {action:"suggest", inbox_id, note}  bins that fit this save (+ what Toni typed/said)
//   POST {action:"album", name}               new album (refine_album)
//   POST {action:"items", ids}                fresh copies of these saves (restore where Toni was)
// Writes: refinement rows, inbox.folder (album out of a catch-all folder),
// inbox.video_route (dropped TikTok -> pending), refine-audio storage.
// Never touches the Instagram self-chat.
// ---------------------------------------------------------------------------

const SUPABASE_URL = Deno.env.get("SUPABASE_URL")!;
const SERVICE_KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const db = createClient(SUPABASE_URL, SERVICE_KEY);
const authClient = createClient(SUPABASE_URL, Deno.env.get("SUPABASE_ANON_KEY")!);

const R2_ACCOUNT_ID = Deno.env.get("R2_ACCOUNT_ID") ?? "";
const R2_BUCKET = Deno.env.get("R2_BUCKET") ?? "capture-media";
const R2_ENDPOINT = `https://${R2_ACCOUNT_ID}.r2.cloudflarestorage.com`;
const r2 = new AwsClient({
  service: "s3",
  region: "auto",
  accessKeyId: Deno.env.get("R2_ACCESS_KEY_ID") ?? "",
  secretAccessKey: Deno.env.get("R2_SECRET_ACCESS_KEY") ?? "",
});

const GEMINI_API_KEY = Deno.env.get("GEMINI_API_KEY") ?? "";
const EMBEDDING_MODEL = Deno.env.get("GEMINI_EMBEDDING_MODEL") ?? "gemini-embedding-2";

async function embed(text: string): Promise<number[] | null> {
  if (!GEMINI_API_KEY) return null;
  const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${EMBEDDING_MODEL}:embedContent?key=${GEMINI_API_KEY}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model: `models/${EMBEDDING_MODEL}`, content: { parts: [{ text }] }, taskType: "SEMANTIC_SIMILARITY", outputDimensionality: 768 }),
  });
  if (!r.ok) { console.error("embed failed", r.status); return null; }
  const j = await r.json();
  return j?.embedding?.values ?? null;
}

const CATCHALL = new Set(["TikTok saves", "Instagram saves", "Instagram see more", "Skip"]);
const TYPES = new Set(["album", "feeling", "project", "skip", "note"]);

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

async function isAllowed(req: Request): Promise<boolean> {
  const token = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
  if (!token) return false;
  if (token === SERVICE_KEY) return true;
  const { data, error } = await authClient.auth.getUser(token);
  return !error && !!data?.user;
}

const objUrl = (key: string) => `${R2_ENDPOINT}/${R2_BUCKET}/${key.split("/").map(encodeURIComponent).join("/")}`;
async function presign(key: string): Promise<string> {
  const signed = await r2.sign(new Request(`${objUrl(key)}?X-Amz-Expires=3600`), { aws: { signQuery: true } });
  return signed.url.toString();
}

async function queue(pile: string, limit: number) {
  const { data, error } = await db.rpc("refine_queue", { p_pile: pile, p_limit: limit });
  if (error) throw error;
  const items = (data?.items ?? []) as Array<Record<string, unknown>>;
  await Promise.all(items.map(async (it) => {
    const k = it.image_key as string | null;
    it.img = k ? await presign(k) : null;
    delete it.image_key;
  }));
  return { left: data?.left ?? 0, items };
}

async function save(body: Record<string, unknown>) {
  const inboxId = String(body.inbox_id || "");
  const picks = (Array.isArray(body.picks) ? body.picks : []) as Array<Record<string, unknown>>;
  const transcript = String(body.transcript || "").trim().slice(0, 8000) || null;
  if (!inboxId) return json({ error: "inbox_id required" }, 400);

  const { data: row, error: e1 } = await db.from("inbox").select("id, source, folder, video_route").eq("id", inboxId).single();
  if (e1 || !row) return json({ error: "save not found" }, 404);
  if (row.source === "instagram_selfchat") return json({ error: "not allowed" }, 403);

  let audioPath: string | null = null;
  if (typeof body.audio_b64 === "string" && body.audio_b64.length > 0) {
    const mime = String(body.audio_mime || "audio/webm").split(";")[0];
    const ext = mime.includes("mp4") ? "m4a" : mime.includes("ogg") ? "ogg" : "webm";
    const bytes = Uint8Array.from(atob(body.audio_b64), (c) => c.charCodeAt(0));
    if (bytes.length > 15_000_000) return json({ error: "voice note too long" }, 413);
    audioPath = `${new Date().toISOString().slice(0, 10)}/${inboxId}-${Date.now()}.${ext}`;
    const { error } = await db.storage.from("refine-audio").upload(audioPath, bytes, { contentType: mime });
    if (error) throw error;
  }

  const clean = picks
    .filter((p) => TYPES.has(String(p.type)))
    .map((p) => ({ type: String(p.type), target: p.target == null ? null : String(p.target), label: p.label == null ? null : String(p.label) }));
  if (!clean.length) clean.push({ type: transcript || audioPath ? "note" : "skip", target: null, label: null });

  const album = clean.find((p) => p.type === "album" && p.target);
  const moveFolder = album && CATCHALL.has(row.folder ?? "Skip") ? album.target : null;
  const wake = row.video_route === "triaged_out" && clean.some((p) => p.type !== "skip");

  const rows = clean.map((p, i) => ({
    session_id: body.session_id || null,
    inbox_id: inboxId,
    target_type: p.type,
    target: p.target,
    target_label: p.label,
    transcript: i === 0 ? transcript : null,
    audio_path: i === 0 ? audioPath : null,
    prev_folder: row.folder,
    prev_route: row.video_route,
  }));
  const { error: e2 } = await db.from("refinement").insert(rows);
  if (e2) throw e2;

  const patch: Record<string, unknown> = {};
  if (moveFolder) patch.folder = moveFolder;
  if (wake) patch.video_route = "pending";
  if (Object.keys(patch).length) {
    const { error } = await db.from("inbox").update(patch).eq("id", inboxId);
    if (error) throw error;
  }
  await db.rpc("refine_apply");
  return json({ ok: true, saved: rows.length, moved_to: moveFolder, woke: wake, audio: !!audioPath });
}

async function undo(body: Record<string, unknown>) {
  const inboxId = String(body.inbox_id || "");
  const { data: rs, error } = await db.from("refinement").select("id, prev_folder, prev_route, audio_path, node_id, target_type, target")
    .eq("inbox_id", inboxId).order("id", { ascending: true });
  if (error) throw error;
  if (!rs?.length) return json({ ok: true, undone: 0 });
  const first = rs[0];
  await db.from("inbox").update({ folder: first.prev_folder, video_route: first.prev_route }).eq("id", inboxId);
  for (const r of rs) {
    if (r.target_type === "project" && r.node_id) {
      await db.from("edge").delete().eq("from_node", r.node_id).eq("to_node", Number(r.target)).eq("rel", "refined_into").eq("origin", "refine");
    }
  }
  const audio = rs.map((r) => r.audio_path).filter(Boolean) as string[];
  if (audio.length) await db.storage.from("refine-audio").remove(audio);
  await db.from("refinement").delete().eq("inbox_id", inboxId);
  return json({ ok: true, undone: rs.length });
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (!(await isAllowed(req))) return json({ error: "Sign in required" }, 401);
  try {
    if (req.method === "GET") {
      const u = new URL(req.url);
      if (u.searchParams.get("view") === "queue") {
        const pile = ["unfiled", "dropped", "all"].includes(u.searchParams.get("pile") || "") ? u.searchParams.get("pile")! : "unfiled";
        return json(await queue(pile, Math.min(30, Number(u.searchParams.get("limit")) || 12)));
      }
      const { data, error } = await db.rpc("refine_bins");
      if (error) throw error;
      return json(data);
    }
    const body = await req.json();
    if (body.action === "save") return await save(body);
    if (body.action === "undo") return await undo(body);
    if (body.action === "suggest") {
      const note = String(body.note || "").trim().slice(0, 2000);
      // only spend an embedding call on a real note (a few words), not every keystroke
      const vec = note.split(/\s+/).length >= 3 ? await embed(note) : null;
      const { data, error } = await db.rpc("refine_suggest", { p_inbox: String(body.inbox_id || ""), p_note_vec: vec ? `[${vec.join(",")}]` : null });
      if (error) throw error;
      return json({ ...data, used_note: !!vec });
    }
    if (body.action === "items") {
      const ids = (Array.isArray(body.ids) ? body.ids : []).map(String).filter((x) => /^[0-9a-f-]{36}$/i.test(x)).slice(0, 300);
      if (!ids.length) return json({ items: [] });
      const { data, error } = await db.rpc("refine_items", { p_ids: ids });
      if (error) throw error;
      const items = (data ?? []) as Array<Record<string, unknown>>;
      await Promise.all(items.map(async (it) => {
        const k = it.image_key as string | null;
        it.img = k ? await presign(k) : null;
        delete it.image_key;
      }));
      return json({ items });
    }
    if (body.action === "album") {
      const name = String(body.name || "").trim().slice(0, 60);
      if (!name) return json({ error: "name required" }, 400);
      const { error } = await db.from("refine_album").upsert({ name }, { onConflict: "name" });
      if (error) throw error;
      return json({ ok: true, name });
    }
    if (body.action === "feeling") {
      const label = String(body.label || "").trim().slice(0, 60);
      if (!label) return json({ error: "label required" }, 400);
      const { data, error } = await db.from("refine_feeling")
        .upsert({ label, note: body.note ? String(body.note).slice(0, 200) : null }, { onConflict: "label" })
        .select("id, label").single();
      if (error) throw error;
      return json({ ok: true, id: data.id, name: data.label });
    }
    return json({ error: "unknown action" }, 400);
  } catch (err) {
    console.error("tonidex-refine error:", err);
    return json({ error: String((err as Error)?.message ?? err) }, 500);
  }
});
