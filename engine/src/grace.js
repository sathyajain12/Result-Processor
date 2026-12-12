import { STATUS, CALC_TYPE } from "./constants.js";
import { isNum, roundSheets } from "./math.js";
import { seriatimOrder } from "./course.js";

// Grace marks. A student gets a pool of 1% of the total ESE maximum of the semester's papers, spent on failed Theory
// papers less than 4 points below a pass mark, the paper with the most credits first, then in seriatim (the user's
// decision, 26 Nov 2026: when the pool cannot cover every paper, the one with the bigger credit is graced): the Gracing Policy's "> 36% and < 40%" at a pass mark of 40.
// A paper takes one kind of grace, and only if it then passes:
//   ESE grace   ESE % is raised to its pass mark; costs the ESE shortfall.
//   COMB grace  ESE % is raised, a whole point at a time, to the lowest at which the paper passes (COMB rounded as the
//               sheets do), CIE untouched; costs the COMB shortfall. Only where the ESE itself passes: a paper short on
//               both is graced on ESE or not at all (policy I-6; the user's decision, 25 Nov 2026).
// Grace is given in ESE %, not in marks (the user's decision, 25 Nov 2026): the marks obtained stay as they are, and a
// shortfall is taken from the pool in percentage points, whatever the paper's ESE maximum. 22 out of 60 is 37% on the
// sheets, 3 points short of 40, so it costs 3. The range and the shortfall both go by the sheets' rounded percentages, so a
// paper is 1, 2 or 3 short: 36.25% is 36 and is not graced (the user's decision, 25 Nov 2026, replacing the exact ones).
// The cost is kept in `marks`, with unit "points"; results computed before 25 Nov 2026 have no unit and really are marks.

const BELOW = 4;   // "> 36%" at a pass mark of 40
const marksOf = x => roundSheets(x, 2);
const effective = p => (p.overrides ? { ...p.course, ...p.overrides } : p.course);

const hasEse = c => (c?.calcType === CALC_TYPE.CIE_AND_ESE || c?.calcType === CALC_TYPE.ESE_ONLY) && isNum(c.eseMax) && c.eseMax > 0;
const isTheory = c => /^(t|th|theory)$/i.test(String(c?.courseType ?? "").trim());
const typeBlank = c => String(c?.courseType ?? "").trim() === "";

// The lowest percentage a grade-point table does not fail.
function tablePass(tables, code) {
  const row = (tables?.[code] || []).find(r => isNum(r.ll) && r.np !== "Fails");
  return row ? row.ll : null;
}

export function passMarks(course, reference) {
  const ese = tablePass(reference.npTables, course.eseNP);
  const table = tablePass(reference.npTables, course.combNP);
  const category = course.passCategory === 2 ? 50 : course.passCategory === 1 ? 40 : 0;
  return { ese, comb: table === null ? (category || null) : Math.max(table, category) };
}

const inWindow = (value, pass) => isNum(value) && isNum(pass) && value < pass && value > pass - BELOW;

// The marks an ESE % stands for, which is how computePaper takes a graced ESE.
const marksAt = (pct, max) => roundSheets((pct * max) / 100, 4);

// The order the pool is spent in: most credits first, then seriatim (CMF Sequence, then course code).
const creditsOf = p => { const c = effective(p)?.credits ?? p.result?.credits; return isNum(c) ? c : 0; };
const byCredits = (a, b) => creditsOf(b) - creditsOf(a) || seriatim(a, b);
const seriatim = (a, b) => seriatimOrder({ sequence: a.course?.sequence, code: a.paperCode }, { sequence: b.course?.sequence, code: b.paperCode });

// 1% of the ESE maximum of the semester's papers. Works on computed or stored papers. Viva and project papers count
// towards the pool even though they are never graced; internal-only and non-credit papers have no ESE and do not.
export function gracePoolOf(papers) {
  const total = papers.reduce((sum, p) => { const c = effective(p); return hasEse(c) ? sum + c.eseMax : sum; }, 0);
  return marksOf(total / 100);
}

// PG, professional and Pre-Ph.D programmes: E1/E2 evaluation, and the first supplementary is the terminal one.
export function isPostgraduate(programme, passCategory) {
  if (passCategory === 2 || passCategory === 3) return true;
  const p = String(programme ?? "").toUpperCase().replace(/[\s.-]/g, "");
  return /^BED/.test(p) || /PPHD|PREPH/.test(p);
}

// What a supplementary attempt has to spend. The terminal attempt (UG second, PG and professional first) gets the full
// pool afresh; an earlier attempt gets what the regular exam left, and nothing if that was used up.
export function supplementaryGrace({ basePapers, postgraduate, attempt }) {
  const pool = gracePoolOf(basePapers);
  const usedBefore = marksOf(basePapers.reduce((sum, p) => sum + (p.grace?.marks ?? 0), 0));
  const terminal = attempt >= (postgraduate ? 1 : 2);
  return { pool, usedBefore: terminal ? 0 : usedBefore, available: terminal ? pool : Math.max(0, marksOf(pool - usedBefore)), attempt, terminal };
}

function raiseEseForComb(p, course, recompute) {
  if (!isNum(course.eseMax) || course.eseMax <= 0 || !isNum(p.result.eseComptPct)) return null;
  // The lowest ESE %, a whole point at a time above the one obtained, at which the paper passes: COMB reaches its pass mark
  // as the sheets round it, and the ESE passes too. CIE 52, ESE 42 at 50/50 is COMB 47; ESE 47 gives COMB 49.5, which
  // the sheets round to 50, so the ESE becomes 47 (not the 48 that makes COMB exactly 50).
  for (let eseToPct = p.result.eseComptPct + 1; eseToPct <= 100; eseToPct++) {
    const gracedMarks = marksAt(eseToPct, course.eseMax);
    const trial = recompute(p, gracedMarks);
    if (trial.status === STATUS.PASS) return { trial, eseToPct, gracedMarks };
  }
  return null;
}

// Grades graced papers in place. `recompute(paper, eseGraced)` re-runs computePaper for a paper with a graced ESE.
// Returns the pool totals plus the papers graced, the ones the pool could not cover, and borderline papers with no Course Type.
export function applyGrace(papers, { available, reference, recompute }) {
  let left = marksOf(available);
  const graced = [], refused = [], noType = [];

  for (const p of [...papers].sort(byCredits)) {
    const c = effective(p);
    const r = p.result;
    if (!hasEse(c) || r.status !== STATUS.FAIL || !isNum(p.eseRaw)) continue;
    if (c.calcType === CALC_TYPE.CIE_AND_ESE && isNum(c.cieMax) && c.cieMax > 0 && !isNum(p.cieRaw)) continue;

    const pass = passMarks(c, reference);
    const eseIn = inWindow(r.eseComptPct, pass.ese);
    const esePasses = !isNum(pass.ese) || (isNum(r.eseComptPct) && r.eseComptPct >= pass.ese);
    const combIn = c.calcType === CALC_TYPE.CIE_AND_ESE && esePasses && inWindow(r.combPct, pass.comb);
    if (!eseIn && !combIn) continue;
    if (!isTheory(c)) { if (typeBlank(c)) noType.push(p); continue; }

    // ESE grace or COMB grace, never both: COMB grace is only for a paper whose ESE passes.
    let grace = null, trial = null;
    if (eseIn) {
      const gracedMarks = marksAt(pass.ese, c.eseMax);
      trial = recompute(p, gracedMarks);
      if (trial.status === STATUS.PASS) {
        grace = { kind: "ESE", unit: "points", marks: marksOf(pass.ese - r.eseComptPct), gracedMarks,
          fromPct: r.eseComptPct, toPct: pass.ese, eseFromPct: r.eseComptPct, eseToPct: pass.ese, combFromPct: r.combPct };
      }
    } else {
      const raised = raiseEseForComb(p, c, recompute);
      if (raised) {
        trial = raised.trial;
        grace = { kind: "COMB", unit: "points", marks: marksOf(pass.comb - r.combPct), gracedMarks: raised.gracedMarks,
          fromPct: r.combPct, toPct: pass.comb, eseFromPct: r.eseComptPct, eseToPct: raised.eseToPct, combFromPct: r.combPct };
      }
    }
    if (!grace) continue;

    if (grace.marks > left) {
      refused.push({ paper: p, needed: grace.marks, left });
      continue;
    }
    p.result = trial;
    p.grace = grace;
    left = marksOf(left - grace.marks);
    graced.push({ paper: p, left });
  }

  return { used: marksOf(available - left), left, graced, refused, noType };
}
