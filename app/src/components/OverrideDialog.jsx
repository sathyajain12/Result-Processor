import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api, enc } from "../api.js";
import { Modal, useToast } from "./ui.jsx";
import { WITHHOLDABLE } from "../../../engine/src/index.js";
import { Icon } from "./icons.jsx";
import { compute, computeState } from "../lib/compute.js";

const TITLES = {
  accept: "Accept this issue",
  withhold: "Withhold this student until the marks arrive",
  "skip-validation": "Skip validation for this paper",
  "exclude-paper": "Leave this paper out for everyone",
  "exclude-student": "Leave this student out of results",
  "student-batch": "Use another batch's course list",
  "course-field": "Change a course value for this student"
};
const HELP = {
  withhold: "The student is shown as Withheld, with no grade, and no longer keeps the batch waiting. It ends by itself: once the marks arrive and results are computed, the result is worked out as usual. You can also stop it on the student's page.",
  accept: "The issue stays on record as accepted and no longer keeps the result pending. Results are recomputed straight away.",
  "skip-validation": "The paper is still graded, but marks checks (missing, too low, above maximum) are not applied. Use for externally conducted papers such as SWAYAM portal exams.",
  "exclude-paper": "The paper is dropped from every student's result, so it does not count towards credits or GPA.",
  "exclude-student": "The student gets no result in this session until the override is revoked.",
  "student-batch": "Expected courses come from the CMF entries for the chosen batch — for detained students.",
  "course-field": "Applies to this student and paper only. Replaces the hand-typed edits that used to be made in the sheet."
};
// Accepting cannot supply marks, so the result goes on waiting for them.
const ACCEPT_WAITING = "The issue stays on record as accepted, but the result still waits for the marks and is not published without them. To let the rest of the batch go ahead meanwhile, use Withhold instead.";
const FIELDS = [["cieMax", "CIE maximum"], ["eseMax", "ESE maximum"], ["credits", "Credits"], ["calcType", "Calculation type"], ["cieWeight", "CIE weight (0–1)"], ["eseWeight", "ESE weight (0–1)"]];

const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`;
// What a Compute did, in a sentence: "640 of 1,634 results are ready, and 1 result changed."
const outcome = r => `${r.releasable.toLocaleString()} of ${r.students.toLocaleString()} results are ready`
  + (typeof r.changedResults === "number" ? `, and ${r.changedResults ? plural(r.changedResults, "result") : "no result"} changed.` : ".");

// Saves an override, recomputes, and says in the dialog how it went: saved and recomputed, saved but not recomputed (with
// Recompute to try again, which does not save it twice), or not saved. Closed before it finishes, it says so in a toast.
export default function OverrideDialog({ sessionId, preset, onClose, onDone }) {
  const [form, setForm] = useState({ reason: "", field: "eseMax", value: "", ...preset });
  const [step, setStep] = useState("form");   // form, saving, computing, done, not-computed
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const progress = useSyncExternalStore(computeState.subscribe, computeState.get);
  const toast = useToast();
  const open = useRef(true);
  useEffect(() => { open.current = true; return () => { open.current = false; }; }, []);
  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }));

  const savedText = form.type === "accept" ? "Issue accepted" : form.type === "withhold" ? "Student withheld" : "Override saved";
  const about = [form.regdNo && `Student ${form.regdNo}`, form.paperCode && `paper ${form.paperCode}`, form.code && `issue ${form.code}`].filter(Boolean).join(", ");
  const busy = step === "saving" || step === "computing";
  const saved = step === "computing" || step === "done" || step === "not-computed";

  const recompute = async () => {
    setStep("computing"); setError(null);
    try {
      const r = await compute(sessionId);   // in this browser (lib/compute.js)
      setResult(r); setStep("done");
      if (!open.current) { toast(`${savedText} successfully. ${outcome(r)}`); onDone?.(r); }
    } catch (e) {
      setError(e.message); setStep("not-computed");
      if (!open.current) { toast(`${savedText}, but the results were not recomputed: ${e.message}`, "error"); onDone?.(); }
    }
  };
  const submit = async () => {
    setStep("saving"); setError(null);
    try {
      await api.post(`/sessions/${enc(sessionId)}/overrides`, form);
    } catch (e) {
      setError(e.message); setStep("form");
      if (!open.current) toast(`The override was not saved: ${e.message}`, "error");
      return;
    }
    await recompute();
  };
  // The page behind is refreshed as the dialog closes, so that a reload there cannot take the message away.
  const close = () => { onClose(); if (step === "done" || step === "not-computed") onDone?.(result); };

  if (saved) {
    return (
      <Modal title={TITLES[form.type]} onClose={close} footer={<>
        {step === "not-computed" && <button className="btn" onClick={recompute}>Recompute</button>}
        <button className="btn primary" key={step} autoFocus onClick={close}>{step === "computing" ? "Close" : "OK"}</button>
      </>}>
        <div className="override-result" role="status" aria-live="polite">
          <p className="override-saved"><Icon name="check" size={22} /><b>{savedText} successfully</b></p>
          {about && <p className="small">{about}</p>}
          {step === "computing" && <p className="small muted">Recomputing results{progress?.label ? `: ${progress.label.toLowerCase()}${progress.total ? ` (${progress.done} of ${progress.total})` : ""}` : ""}…</p>}
          {step === "done" && <p>Results have been recomputed. {outcome(result)}</p>}
        </div>
        {step === "not-computed" && <div className="notice red" role="alert" style={{ margin: 0 }}>The results were not recomputed, so they do not show it yet: {error}</div>}
      </Modal>
    );
  }

  return (
    <Modal title={TITLES[form.type]} onClose={close} footer={<>
      <button className="btn" onClick={close}>Cancel</button>
      <button className="btn primary" disabled={busy || form.reason.trim().length < 5} onClick={submit}>{busy ? "Saving…" : form.type === "withhold" ? "Withhold" : "Save override"}</button>
    </>}>
      <p className="muted small">{form.type === "accept" && form.regdNo && WITHHOLDABLE.has(form.code) ? ACCEPT_WAITING : HELP[form.type]}</p>
      <p className="small">{about}</p>
      {form.type === "course-field" && (
        <div className="row">
          <label>Field<select value={form.field} onChange={set("field")}>{FIELDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label>New value<input value={form.value} onChange={set("value")} inputMode="decimal" /></label>
        </div>
      )}
      {form.type === "student-batch" && <label>Batch to use<input value={form.value} onChange={set("value")} placeholder="e.g. 2024" /></label>}
      <label>Reason, recorded in the audit trail<textarea value={form.reason} onChange={set("reason")} autoFocus placeholder={form.type === "withhold" ? "e.g. SWAYAM exam not yet conducted" : "e.g. ESE conducted out of 200 as per Board of Studies note dated 12 March"} /></label>
      {error && <div className="notice red" role="alert" style={{ margin: 0 }}>The override was not saved: {error}</div>}
    </Modal>
  );
}
