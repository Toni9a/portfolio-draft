import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";
import { createEmptyCard, fsrs, Rating, type Card, type Grade } from "npm:ts-fsrs@4.7.0";

// ---------------------------------------------------------------------------
// telegram-daily  (third bot, "Toni Daily": Retain quiz now, Daily Picks later)
//
// Deploy with --no-verify-jwt (verify_jwt: false): Telegram can't send a Supabase JWT.
// Routes:
//   POST /telegram-daily          Telegram webhook. Needs X-Telegram-Bot-Api-Secret-Token and the
//                                 sender must be TELEGRAM_ALLOWED_USER_ID.
//   POST /telegram-daily/send     Evening quiz. pg_cron calls it at 18:00 and 19:00 UTC; it only
//                                 sends at 19:xx Europe/London, once a day. Body {"force":true}
//                                 skips the clock and the once-a-day check.
//   POST /telegram-daily/setup    Points the bot's webhook at this function and sets its commands.
//   The two cron routes need x-cron-secret = Vault secret daily_cron_secret (see migration
//   20261202000100_retain.sql), checked through public.daily_cron_secret_ok.
//
// Secrets: TG_DAILY_BOT_TOKEN, TG_DAILY_WEBHOOK_SECRET (this bot), TELEGRAM_ALLOWED_USER_ID,
// GEMINI_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY (shared).
// Cards are made by scripts/make_retain_cards.py.
// ---------------------------------------------------------------------------

const BOT_TOKEN = Deno.env.get("TG_DAILY_BOT_TOKEN") ?? "";
const WEBHOOK_SECRET = Deno.env.get("TG_DAILY_WEBHOOK_SECRET") ?? "";
const ALLOWED_USER_ID = Deno.env.get("TELEGRAM_ALLOWED_USER_ID") ?? "";
const GEMINI_API_KEY = Deno.env.get("GEMINI_API_KEY") ?? "";
const GEMINI_MODEL = "gemini-flash-latest";
const SUPABASE_URL = Deno.env.get("SUPABASE_URL")!;

const supabase = createClient(SUPABASE_URL, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
const TG_API = `https://api.telegram.org/bot${BOT_TOKEN}`;
const scheduler = fsrs();

const CARDS_PER_EVENING = 3;
const NEW_CARDS_PER_EVENING = 2; // never-seen cards allowed in one evening, so new ones trickle in

type CardRow = {
  id: number;
  inbox_id: string;
  kind: "mcq" | "recall";
  question: string;
  answer: string;
  options: string[] | null;
  correct_index: number | null;
  source_quote: string | null;
  fsrs: Record<string, unknown> | null;
  reps: number;
  lapses: number;
  pending_msg_id: number | null;
  context: string | null;
};

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const GRADE_LABEL: Record<number, string> = { 1: "❌ Again", 2: "😬 Hard", 3: "✅ Good", 4: "🌟 Easy" };

// ---------------------------------------------------------------------------
// Telegram
// ---------------------------------------------------------------------------

async function tg(method: string, payload: Record<string, unknown>) {
  const res = await fetch(`${TG_API}/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const json = await res.json();
  if (!json.ok) console.error(`Telegram ${method} failed:`, json.error_code, json.description);
  return json;
}

function sendText(chatId: number | string, text: string, extra: Record<string, unknown> = {}) {
  return tg("sendMessage", {
    chat_id: chatId,
    text: text.slice(0, 4000),
    parse_mode: "HTML",
    link_preview_options: { is_disabled: true },
    ...extra,
  });
}

async function downloadVoice(fileId: string): Promise<string | null> {
  const f = await tg("getFile", { file_id: fileId });
  const path = f?.result?.file_path;
  if (!path) return null;
  const res = await fetch(`https://api.telegram.org/file/bot${BOT_TOKEN}/${path}`);
  if (!res.ok) return null;
  const buf = new Uint8Array(await res.arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return btoa(bin);
}

// ---------------------------------------------------------------------------
// FSRS
// ---------------------------------------------------------------------------

function loadCard(row: CardRow): Card {
  if (!row.fsrs) return createEmptyCard(new Date());
  const c = row.fsrs as any;
  return { ...c, due: new Date(c.due), last_review: c.last_review ? new Date(c.last_review) : undefined } as Card;
}

async function recordReview(row: CardRow, grade: Grade, answerText: string | null, feedback: string | null) {
  const now = new Date();
  const { card } = scheduler.next(loadCard(row), now, grade);
  const { error } = await supabase
    .from("retain_card")
    .update({
      fsrs: card,
      due_at: card.due.toISOString(),
      reps: row.reps + 1,
      lapses: row.lapses + (grade === Rating.Again ? 1 : 0),
      last_grade: grade,
      last_reviewed_at: now.toISOString(),
      pending_msg_id: null,
    })
    .eq("id", row.id);
  if (error) throw error;
  await supabase.from("retain_review").insert({ card_id: row.id, answer_text: answerText, grade, feedback });
  return card.due as Date;
}

function untilText(due: Date): string {
  const days = Math.round((due.getTime() - Date.now()) / 86_400_000);
  if (days <= 0) return "later today";
  if (days === 1) return "tomorrow";
  if (days < 30) return `in ${days} days`;
  return `in about ${Math.round(days / 30)} month${days >= 45 ? "s" : ""}`;
}

// ---------------------------------------------------------------------------
// Asking
// ---------------------------------------------------------------------------

async function sourceLine(inboxId: string): Promise<string> {
  const { data } = await supabase.from("inbox").select("url, title, author_handle").eq("id", inboxId).maybeSingle();
  if (!data) return "";
  const who = data.author_handle ? `@${esc(data.author_handle)}` : "source";
  return data.url ? `<a href="${esc(data.url)}">${who}</a>` : who;
}

// "📺 @creator: what the video is about" so a question can be placed before it's answered.
async function contextLine(row: CardRow): Promise<string> {
  const { data } = await supabase.from("inbox").select("url, title, author_handle, video_notes").eq("id", row.inbox_id).maybeSingle();
  const handle = data?.video_notes?.creator || data?.author_handle;
  const title = data?.title && !/^TikTok video #\d+$/.test(data.title) ? data.title : "";
  const about = row.context || title.slice(0, 80);
  const who = handle ? `@${esc(String(handle))}` : "a save";
  const link = data?.url ? `<a href="${esc(data.url)}">${who}</a>` : who;
  return `📺 ${link}${about ? `: ${esc(about)}` : ""}`;
}

async function askCard(chatId: number | string, row: CardRow) {
  const ctx = await contextLine(row);
  if (row.kind === "mcq" && row.options) {
    const buttons = row.options.map((o, i) => [{ text: o.slice(0, 60), callback_data: `mcq:${row.id}:${i}` }]);
    const r = await sendText(chatId, `${ctx}\n\n🧠 ${esc(row.question)}`, { reply_markup: { inline_keyboard: buttons } });
    if (r.ok) await supabase.from("retain_card").update({ pending_msg_id: r.result.message_id }).eq("id", row.id);
    return;
  }
  const r = await sendText(
    chatId,
    `${ctx}\n\n🧠 ${esc(row.question)}\n\n<i>Reply to this message with your answer, typed or as a voice note.</i>`,
    {
      reply_markup: { inline_keyboard: [[{ text: "🤷 Show me the answer", callback_data: `show:${row.id}` }]] },
    },
  );
  if (r.ok) await supabase.from("retain_card").update({ pending_msg_id: r.result.message_id }).eq("id", row.id);
}

async function pickDueCards(): Promise<CardRow[]> {
  const nowIso = new Date().toISOString();
  const cols = "id, inbox_id, kind, question, answer, options, correct_index, source_quote, fsrs, reps, lapses, pending_msg_id, context";
  const { data: seen, error: e1 } = await supabase
    .from("retain_card").select(cols).eq("suspended", false).gt("reps", 0).lte("due_at", nowIso)
    .order("due_at").limit(CARDS_PER_EVENING);
  if (e1) throw e1;
  const room = Math.min(NEW_CARDS_PER_EVENING, CARDS_PER_EVENING - (seen?.length ?? 0));
  let fresh: CardRow[] = [];
  if (room > 0) {
    const { data, error } = await supabase
      .from("retain_card").select(cols).eq("suspended", false).eq("reps", 0)
      .order("created_at").order("id").limit(room);
    if (error) throw error;
    fresh = (data ?? []) as CardRow[];
  }
  return [...((seen ?? []) as CardRow[]), ...fresh];
}

async function sendQuiz(chatId: number | string): Promise<number> {
  const cards = await pickDueCards();
  if (!cards.length) {
    await sendText(chatId, "🧠 Nothing due tonight. Nice.");
    return 0;
  }
  const head = await sendText(chatId, `🌙 <b>Tonight's Retain</b> · ${cards.length} question${cards.length > 1 ? "s" : ""}`);
  // Usually "chat not found": the bot can't message anyone who hasn't pressed Start in it.
  if (!head.ok) throw new Error(`Couldn't message the chat: ${head.description ?? "unknown error"}`);
  for (const c of cards) await askCard(chatId, c);
  return cards.length;
}

// ---------------------------------------------------------------------------
// Answering
// ---------------------------------------------------------------------------

async function getCard(id: number): Promise<CardRow | null> {
  const { data } = await supabase.from("retain_card").select("*").eq("id", id).maybeSingle();
  return (data as CardRow) ?? null;
}

async function reveal(chatId: number, row: CardRow, headline: string, due: Date, feedback?: string) {
  const lines = [headline];
  if (feedback) lines.push(esc(feedback));
  lines.push(`<b>Answer:</b> ${esc(row.answer)}`);
  if (row.source_quote) lines.push(`<i>“${esc(row.source_quote.slice(0, 300))}”</i>`);
  const src = await sourceLine(row.inbox_id);
  lines.push(`${src ? src + " · " : ""}next ${untilText(due)}`);
  await sendText(chatId, lines.join("\n\n"));
}

async function gradeRecall(row: CardRow, answer: { text?: string; audioB64?: string }) {
  const prompt =
    "You mark a spaced-repetition flashcard answer. Be fair, not pedantic: the gist and the key idea matter, " +
    "exact wording doesn't. If the answer is audio, transcribe it first.\n" +
    `QUESTION: ${row.question}\nEXPECTED ANSWER: ${row.answer}\nSOURCE: ${row.source_quote ?? ""}\n` +
    (answer.text ? `THEIR ANSWER: ${answer.text}\n` : "THEIR ANSWER: in the attached audio.\n") +
    'Return ONLY JSON: {"grade":1|2|3|4,"feedback":"one or two short sentences, second person","transcript":"..."}. ' +
    "grade: 1 wrong or blank, 2 partly right or missing the key idea, 3 right, 4 right and complete with no hesitation. " +
    "transcript: the words heard if audio was given, else ''.";
  const parts: unknown[] = [{ text: prompt }];
  if (answer.audioB64) parts.push({ inlineData: { mimeType: "audio/ogg", data: answer.audioB64 } });
  const res = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent?key=${GEMINI_API_KEY}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ contents: [{ role: "user", parts }], generationConfig: { responseMimeType: "application/json" } }),
    },
  );
  const json = await res.json();
  const text = json?.candidates?.[0]?.content?.parts?.[0]?.text;
  if (!text) throw new Error(`Gemini returned no text (status ${res.status})`);
  const parsed = JSON.parse(text);
  const g = Math.min(4, Math.max(1, Math.round(Number(parsed.grade) || 1))) as Grade;
  return { grade: g, feedback: String(parsed.feedback ?? ""), transcript: String(parsed.transcript ?? "") };
}

async function handleCallback(cq: any) {
  await tg("answerCallbackQuery", { callback_query_id: cq.id });
  if (String(cq.from?.id ?? "") !== ALLOWED_USER_ID) return;
  const chatId: number = cq.message?.chat?.id;
  const [action, idRaw, arg] = String(cq.data ?? "").split(":");
  const row = await getCard(Number(idRaw));
  if (!row) return void (await sendText(chatId, "That card no longer exists."));
  if (row.pending_msg_id !== cq.message?.message_id) {
    return void (await sendText(chatId, "Already answered that one. It'll come back when it's due."));
  }
  // Strip the buttons so the same question can't be answered twice.
  await tg("editMessageReplyMarkup", { chat_id: chatId, message_id: cq.message.message_id, reply_markup: { inline_keyboard: [] } });

  if (action === "mcq" && row.options && row.correct_index !== null) {
    const picked = Number(arg);
    const right = picked === row.correct_index;
    const grade = right ? Rating.Good : Rating.Again;
    const due = await recordReview(row, grade, row.options[picked] ?? null, null);
    return void (await reveal(chatId, row, right ? "✅ Right." : `❌ Not quite. You picked “${esc(row.options[picked] ?? "?")}”.`, due));
  }
  if (action === "show") {
    const due = await recordReview(row, Rating.Again, null, "asked to see the answer");
    return void (await reveal(chatId, row, "🤷 Here it is.", due));
  }
}

async function handleMessage(msg: any) {
  if (String(msg.from?.id ?? "") !== ALLOWED_USER_ID) return; // silently ignore anyone else
  const chatId: number = msg.chat.id;
  const text: string = typeof msg.text === "string" ? msg.text.trim() : "";

  const cmd = text.match(/^\/(\w+)(?:@\w+)?/);
  if (cmd) {
    const name = cmd[1].toLowerCase();
    if (name === "quiz") return void (await sendQuiz(chatId));
    if (name === "stats") return void (await sendStats(chatId));
    return void (await sendText(chatId, HELP));
  }

  // An answer to a recall question: a reply to the question, or else the latest unanswered one.
  let row: CardRow | null = null;
  const replyTo = msg.reply_to_message?.message_id;
  if (replyTo) {
    const { data } = await supabase.from("retain_card").select("*").eq("pending_msg_id", replyTo).maybeSingle();
    row = data as CardRow | null;
  }
  if (!row) {
    const { data } = await supabase
      .from("retain_card").select("*").eq("kind", "recall").not("pending_msg_id", "is", null)
      .order("pending_msg_id", { ascending: false }).limit(1).maybeSingle();
    row = data as CardRow | null;
  }
  if (!row || row.kind !== "recall") {
    return void (await sendText(chatId, "No question waiting for an answer. /quiz asks what's due now."));
  }

  let audioB64: string | undefined;
  if (msg.voice) {
    audioB64 = (await downloadVoice(msg.voice.file_id)) ?? undefined;
    if (!audioB64) return void (await sendText(chatId, "⚠️ Couldn't download that voice note. Try again?"));
  } else if (!text) {
    return void (await sendText(chatId, "Answer with text or a voice note."));
  }

  await tg("sendChatAction", { chat_id: chatId, action: "typing" });
  const result = await gradeRecall(row, { text: text || undefined, audioB64 });
  await tg("editMessageReplyMarkup", { chat_id: chatId, message_id: row.pending_msg_id, reply_markup: { inline_keyboard: [] } });
  const due = await recordReview(row, result.grade, text || result.transcript || null, result.feedback);
  const heard = result.transcript ? `🎙 “${esc(result.transcript.slice(0, 200))}”\n\n` : "";
  await reveal(chatId, row, `${heard}${GRADE_LABEL[result.grade]}`, due, result.feedback);
}

async function sendStats(chatId: number) {
  const { data } = await supabase.from("retain_card").select("reps, due_at, last_grade").eq("suspended", false);
  const rows = data ?? [];
  const now = Date.now();
  const seen = rows.filter((r) => r.reps > 0);
  const due = seen.filter((r) => new Date(r.due_at).getTime() <= now).length;
  const good = seen.filter((r) => (r.last_grade ?? 0) >= 3).length;
  await sendText(
    chatId,
    `📊 <b>Retain</b>\n${rows.length} cards · ${seen.length} seen · ${rows.length - seen.length} new\n` +
      `${due} due now · last answer right on ${good} of ${seen.length || 0}`,
  );
}

const HELP =
  "🧠 <b>Toni Daily</b>\n\n" +
  "Every evening at 7pm I quiz you on things you saved, spaced out so they stick.\n\n" +
  "• Multiple choice: tap an answer.\n" +
  "• Open questions: reply with text or a voice note and I'll mark it against the source.\n\n" +
  "/quiz ask what's due now · /stats how it's going";

// ---------------------------------------------------------------------------
// Cron routes
// ---------------------------------------------------------------------------

function londonHour(d = new Date()): number {
  return Number(new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", hour: "2-digit", hour12: false }).format(d));
}
function londonDay(d = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London" }).format(d); // YYYY-MM-DD
}

async function cronSend(force: boolean): Promise<Response> {
  if (!force && londonHour() !== 19) return Response.json({ skipped: "not 19:00 in London" });
  const day = londonDay();
  if (!force) {
    const { error } = await supabase.from("daily_send_log").insert({ day });
    if (error) return Response.json({ skipped: "already sent today" }); // primary key clash
  }
  try {
    const n = await sendQuiz(ALLOWED_USER_ID); // private chat id == user id
    await supabase.from("daily_send_log").upsert({ day, cards: n });
    return Response.json({ sent: n });
  } catch (err) {
    if (!force) await supabase.from("daily_send_log").delete().eq("day", day); // let a later tick retry
    console.error("evening send failed:", err);
    return Response.json({ error: String(err) }, { status: 502 });
  }
}

async function cronSetup(): Promise<Response> {
  const url = `${SUPABASE_URL}/functions/v1/telegram-daily`;
  const hook = await tg("setWebhook", {
    url,
    secret_token: WEBHOOK_SECRET,
    allowed_updates: ["message", "callback_query"],
    drop_pending_updates: true,
  });
  const cmds = await tg("setMyCommands", {
    commands: [
      { command: "quiz", description: "Ask what's due now" },
      { command: "stats", description: "How Retain is going" },
      { command: "help", description: "What this bot does" },
    ],
  });
  const info = await tg("getWebhookInfo", {});
  return Response.json({ webhook: hook.ok, commands: cmds.ok, url: info?.result?.url, pending: info?.result?.pending_update_count });
}

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------

const seenUpdates: number[] = []; // drop Telegram re-deliveries within a warm instance

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") return new Response("Method not allowed", { status: 405 });
  if (!WEBHOOK_SECRET || !BOT_TOKEN || !ALLOWED_USER_ID) {
    console.error("telegram-daily: secrets not configured.");
    return new Response("Not configured", { status: 503 });
  }

  const path = new URL(req.url).pathname.replace(/\/+$/, "");
  if (path.endsWith("/send") || path.endsWith("/setup")) {
    const given = req.headers.get("x-cron-secret") ?? "";
    const { data: ok } = await supabase.rpc("daily_cron_secret_ok", { p_secret: given });
    if (ok !== true) return new Response("Unauthorized", { status: 401 });
    try {
      if (path.endsWith("/setup")) return await cronSetup();
      const body = await req.json().catch(() => ({}));
      return await cronSend(body?.force === true);
    } catch (err) {
      console.error("cron route error:", err);
      return new Response("Error", { status: 500 });
    }
  }

  if (req.headers.get("x-telegram-bot-api-secret-token") !== WEBHOOK_SECRET) {
    console.warn("Rejected webhook call: bad or missing secret token header.");
    return new Response("Unauthorized", { status: 401 });
  }
  let update: any;
  try {
    update = await req.json();
  } catch {
    return new Response("Bad request", { status: 400 });
  }
  if (typeof update.update_id === "number") {
    if (seenUpdates.includes(update.update_id)) return new Response("OK");
    seenUpdates.push(update.update_id);
    if (seenUpdates.length > 50) seenUpdates.shift();
  }
  try {
    if (update.callback_query) await handleCallback(update.callback_query);
    else if (update.message) await handleMessage(update.message);
  } catch (err) {
    console.error("Unhandled error processing update:", err);
    const chatId = update.message?.chat?.id ?? update.callback_query?.message?.chat?.id;
    if (chatId) await sendText(chatId, "⚠️ Hit an error there. Try again in a moment?");
  }
  return new Response("OK");
});
