import { normalizePaperCode } from "./session.js";

// SLD (Specific Learning Disability) students write a separate paper, set out of its own maximum (often 50 or 60 where the
// regular paper is out of 100). Their marks come from a separate Marks Statement whose course code ends in SLD, such as
// "UPOL-101_SLD" or "UELL-502-SLD", and are stored under the paper's own code. Each such sheet's maximum becomes that
// student's maximum for that paper, so 37 out of 60 is graded as 62%, not 37%.

export const isSldCode = code => /[-_\s]SLD\s*$/i.test(String(code ?? ""));

// Mark sheets -> course-field overrides, per student and paper: { cieMax | eseMax } plus sldCieMax | sldEseMax, which only
// labels the paper (the Grade register remarks on it). They go before any admin edit, so an edit on the student page wins.
//   sheets: [{ courseCode, component: "CIE" | "ESE", maxMarks, keys: ["<regd>|<paper code>", ...] }]
export function sldOverrides(sheets) {
  const out = [];
  for (const s of sheets) {
    const max = Number(s.maxMarks);
    if (!isSldCode(s.courseCode) || !Number.isFinite(max) || max <= 0) continue;
    const comp = s.component === "CIE" ? "Cie" : s.component === "ESE" ? "Ese" : null;
    if (!comp) continue;
    for (const key of s.keys || []) {
      const [regdNo, raw] = String(key).split("|");
      const paperCode = normalizePaperCode(raw);   // the same form the engine keys marks by
      if (!regdNo || !paperCode) continue;
      const base = { type: "course-field", regdNo, paperCode, reason: `SLD Marks Statement ${String(s.courseCode).trim()}`, sld: true };
      out.push({ ...base, field: `${comp.toLowerCase()}Max`, value: max }, { ...base, field: `sld${comp}Max`, value: max });
    }
  }
  return out;
}

// A sheet set to be graded out of a maximum of its own (marksheets.own_max, 60 say): one campus wrote the paper out of 60
// where the course is out of 100. `fetchedMax` is that maximum once the stored marks were fetched and found to be out of it
// (agreedMax), so marks fetched before, out of the course's maximum, are not regraded by mistake. Like an SLD sheet's, an edit on the student page wins.
//   sheets: [{ courseCode, component, ownMax, fetchedMax, keys: ["<regd>|<paper code>", ...] }]
export function ownMaxOverrides(sheets) {
  const out = [];
  for (const s of sheets) {
    const max = Number(s.fetchedMax);
    const field = s.component === "CIE" ? "cieMax" : s.component === "ESE" ? "eseMax" : null;
    if (!s.ownMax || !field || !Number.isFinite(max) || max <= 0 || isSldCode(s.courseCode)) continue;
    for (const key of s.keys || []) {
      const [regdNo, raw] = String(key).split("|");
      const paperCode = normalizePaperCode(raw);
      if (regdNo && paperCode) out.push({ type: "course-field", regdNo, paperCode, field, value: max, reason: `Marks Statement out of ${max}` });
    }
  }
  return out;
}

// The maximum, if the sheet's marks really are out of it: no mark above it, and each percent the sheet shows is the mark's
// percent of it (the sheets round to a whole number). Else null: a sheet with 44 shown as 44% is not out of 60.
//   rows: [{ raw, percent }] as read from the Marks Statement
export function agreedMax(maxMarks, rows) {
  const max = Number(maxMarks);
  if (!Number.isFinite(max) || max <= 0) return null;
  const number = v => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
  const marked = rows.filter(r => number(r.raw));
  const fits = r => Number(r.raw) <= max && (!number(r.percent) || Math.abs(Number(r.percent) - (Number(r.raw) / max) * 100) <= 1);
  return marked.length && marked.every(fits) ? max : null;
}
