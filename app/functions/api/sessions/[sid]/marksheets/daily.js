import { json, readJson, HttpError } from "../../../../_lib/http.js";
import { first, run, audit } from "../../../../_lib/db.js";
import { requireRole } from "../../../../_lib/auth.js";

// Stop or start fetching marks from the Mark sheets for this session ("Stop fetching" / "Start fetching" on the Mark sheets
// page). While stopped, the daily job skips the session and Fetch CIE / ESE marks and Fetch now are refused (fetch.js,
// check.js). Starting again picks up where the morning check left off.
export async function onRequestPost({ env, request, params, data }) {
  requireRole(data.user, "operator");
  const db = env.DB;
  const body = await readJson(request).catch(() => ({}));
  if (typeof body.paused !== "boolean") throw new HttpError(400, "Say whether fetching is to be stopped (paused: true) or started (paused: false)");
  const s = await first(db, "SELECT id FROM exam_sessions WHERE id = ?", params.sid);
  if (!s) throw new HttpError(404, "No such session");
  if (body.paused) await run(db, "UPDATE exam_sessions SET daily_paused_at = datetime('now'), daily_paused_by = ? WHERE id = ?", data.user.email, params.sid);
  else await run(db, "UPDATE exam_sessions SET daily_paused_at = NULL, daily_paused_by = NULL WHERE id = ?", params.sid);
  await audit(db, data.user.email, params.sid, body.paused ? "stop-fetching" : "start-fetching", params.sid, {});
  const after = await first(db, "SELECT daily_paused_at, daily_paused_by FROM exam_sessions WHERE id = ?", params.sid);
  return json({ paused: !!after.daily_paused_at, pausedAt: after.daily_paused_at, pausedBy: after.daily_paused_by });
}
