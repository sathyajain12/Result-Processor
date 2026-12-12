import { test } from "node:test";
import assert from "node:assert/strict";
import { processSession, mergeSupplementary, compactPaper, supplementaryGrace, gracePoolOf, isPostgraduate, POLICY, EXCEPTION, STUDENT_STATE } from "../src/index.js";

const IA = [{ ll: 0, np: "Fails" }, { ll: 40, np: 4 }, { ll: 45, np: 5 }, { ll: 55, np: 6 }, { ll: 65, np: 7 }, { ll: 75, np: 8 }, { ll: 85, np: 9 }, { ll: 95, np: 9.5 }, { ll: 100, np: 10 }];
const IB = [{ ll: 0, np: "Fails" }, { ll: 50, np: 5 }, { ll: 55, np: 6 }, { ll: 65, np: 7 }, { ll: 75, np: 8 }, { ll: 85, np: 9 }, { ll: 95, np: 9.5 }, { ll: 100, np: 10 }];

const theory = (code, over = {}) => ({ code, title: code, programmes: "BCOM", semester: "V", category: "DSC", credits: 4, cieMax: 50, eseMax: 100,
  cieWeight: 0.5, eseWeight: 0.5, calcType: 2, courseType: "Theory", cieNP: "I-A", eseNP: "I-A", combNP: "I-A", passCategory: 1, weightageCategory: 1, batches: [], ...over });

const referenceFor = courses => ({
  courses, npTables: { "I-A": IA, "I-B": IB }, weightage: { 1: { cie: 0.5, ese: 0.5 } },
  gradeTables: { "II-B": [{ ll: 0, ul: 3.9, lg: "F", qa: "Fail" }, { ll: 4, ul: 10, lg: "P", qa: "Pass" }] },
  programmes: { BCOM: { gradeTable: "II-B", passCategory: 1 }, MSC: { gradeTable: "II-B", passCategory: 2 }, MTECH: { gradeTable: "II-B", passCategory: 3 } }
});

// rows: [paperCode, cie, ese]
function grade(courses, rows, { programme = "BCOM", gracePool = null, policy = POLICY.DEFAULT, grace = true } = {}) {
  const courses2 = courses.map(c => ({ ...c, programmes: programme }));
  const students = { S1: { regdNo: "S1", name: "S1", programme, semester: "V", batch: "", semCredits: null } };
  const reference = referenceFor(courses2);
  const out = processSession({
    reference, students, policy, gracePool, grace,
    cie: rows.filter(r => r[1] !== undefined && r[1] !== null).map(([paperCode, cie]) => ({ regdNo: "S1", paperCode, raw: cie })),
    ese: rows.filter(r => r[2] !== undefined && r[2] !== null).map(([paperCode, , ese]) => ({ regdNo: "S1", paperCode, raw: ese }))
  });
  const r = out.results[0];
  return { r, out, reference, students, paper: code => r.papers.find(p => p.paperCode === code), codes: c => out.exceptions.filter(e => e.code === c) };
}

const TABLE_COURSES = [
  theory("UCOM-501"), theory("UCOM-502"), theory("UCOM-503"), theory("UCOM-504"), theory("UCOM-505"),
  theory("UCOM-506", { eseMax: 0, calcType: 3, eseWeight: 0, cieWeight: 1 }),
  // Non-credit: as in the real CMF, both maximums are 0 and no marks exist, so it never becomes a paper.
  theory("UCOM-507", { cieMax: 0, eseMax: 0, calcType: 5, credits: 0, courseType: "--" })
];

test("the Controller's example: pool 5, spent in seriatim", () => {
  const g = grade(TABLE_COURSES, [
    ["UCOM-501", 30, 39], ["UCOM-502", 30, 37], ["UCOM-503", 30, 38], ["UCOM-504", 30, 39], ["UCOM-505", 40, 77], ["UCOM-506", 40]
  ]);
  assert.equal(g.r.grace.pool, 5);
  assert.deepEqual(["UCOM-501", "UCOM-502", "UCOM-504"].map(c => [g.paper(c).grace.marks, g.paper(c).result.eseComptPct, g.paper(c).result.status]),
    [[1, 40, "Pass"], [3, 40, "Pass"], [1, 40, "Pass"]]);
  assert.equal(g.paper("UCOM-503").grace, undefined);
  assert.equal(g.paper("UCOM-503").result.status, "Fails");
  assert.equal(g.paper("UCOM-505").grace, undefined);
  assert.equal(g.paper("UCOM-506").grace, undefined);
  assert.equal(g.paper("UCOM-507"), undefined);
  assert.equal(g.r.grace.used, 5);
  assert.equal(g.r.grace.left, 0);
  const refused = g.codes(EXCEPTION.GRACE_NOT_AVAILABLE);
  assert.equal(refused.length, 1);
  assert.equal(refused[0].paperCode, "UCOM-503");
  assert.match(refused[0].message, /needs 2 grace points, but only 1 of the pool of 5/);
  assert.equal(g.codes(EXCEPTION.GRACE_APPLIED).length, 3);
  assert.deepEqual(g.r.failedCourses, ["UCOM-503"]);
});

test("a session set to give no grace leaves failed papers failed, with no grace issues", () => {
  const g = grade(TABLE_COURSES, [
    ["UCOM-501", 30, 39], ["UCOM-502", 30, 37], ["UCOM-503", 30, 38], ["UCOM-504", 30, 39], ["UCOM-505", 40, 77], ["UCOM-506", 40]
  ], { grace: false });
  for (const c of ["UCOM-501", "UCOM-502", "UCOM-503", "UCOM-504"]) {
    assert.equal(g.paper(c).grace, undefined);
    assert.equal(g.paper(c).result.status, "Fails");
  }
  assert.deepEqual([g.r.grace.used, g.r.grace.off], [0, true]);
  assert.equal(g.out.exceptions.filter(e => /^GRACE_/.test(e.code)).length, 0);
});

test("seriatim follows course code, not the order marks arrived", () => {
  const g = grade([theory("UCOM-501", { eseMax: 100 }), theory("UCOM-502")], [["UCOM-502", 30, 38], ["UCOM-501", 30, 38]]);
  assert.equal(g.r.grace.pool, 2);
  assert.equal(g.paper("UCOM-501").grace.marks, 2);
  assert.equal(g.paper("UCOM-502").grace, undefined);
});

test("seriatim follows the CMF Sequence before course code", () => {
  // Pool 2 covers one paper needing 2. UPHY-201 (Sequence 3) comes before UCHM-203 (Sequence 4), though its code sorts later.
  const g = grade([theory("UPHY-201", { sequence: "3" }), theory("UCHM-203", { sequence: "4" })], [["UPHY-201", 30, 38], ["UCHM-203", 30, 38]]);
  assert.equal(g.paper("UPHY-201").grace.marks, 2);
  assert.equal(g.paper("UCHM-203").grace, undefined);
});

test("the pool goes to the paper with more credits first, whatever the seriatim order", () => {
  // As 26030105003: pool 3.4 (two papers out of 60 and others), UENG-101 (3 credits, 38%) comes first in seriatim,
  // UBBA-101 (4 credits, 37%) after it. Only one can be covered: the 4-credit paper gets it.
  const courses = [theory("A-101", { credits: 3, eseMax: 100, sequence: "1" }), theory("B-101", { credits: 4, eseMax: 100, sequence: "2" }), theory("C-101", { credits: 4, eseMax: 140, sequence: "3" })];
  const g = grade(courses, [["A-101", 30, 38], ["B-101", 30, 37], ["C-101", 40, 100]]);
  assert.equal(g.r.grace.pool, 3.4);
  assert.deepEqual([g.paper("B-101").grace?.marks, g.paper("B-101").result.status], [3, "Pass"]);
  assert.deepEqual([g.paper("A-101").grace, g.paper("A-101").result.status], [undefined, "Fails"]);
  assert.match(g.codes(EXCEPTION.GRACE_NOT_AVAILABLE)[0].message, /^A-101 needs 2 grace points, but only 0.4/);
});

test("papers with the same credits are graced in seriatim, and a smaller paper still gets what is left", () => {
  const courses = [theory("A-101", { credits: 2, sequence: "1" }), theory("B-101", { credits: 4, sequence: "2" }), theory("C-101", { credits: 4, sequence: "3" })];
  const g = grade(courses, [["A-101", 30, 39], ["B-101", 30, 38], ["C-101", 30, 38]]);
  assert.equal(g.r.grace.pool, 3);
  assert.deepEqual(["B-101", "C-101", "A-101"].map(c => g.paper(c).grace?.marks ?? null), [2, null, 1]);
});

test("a paper out of 50 makes the pool 4.5 and its shortfall costs percentage points, not marks", () => {
  const courses = [theory("A-1", { eseMax: 50 }), theory("A-2"), theory("A-3"), theory("A-4"), theory("A-5")];
  const g = grade(courses, [["A-1", 30, 19], ["A-2", 40, 70], ["A-3", 40, 70], ["A-4", 40, 70], ["A-5", 40, 70]]);
  assert.equal(g.r.grace.pool, 4.5);
  const p = g.paper("A-1");
  assert.equal(p.grace.marks, 2);   // 19/50 is 38%
  assert.equal(p.grace.unit, "points");
  assert.equal(p.grace.gracedMarks, 20);
  assert.equal(p.result.eseComptPct, 40);
  assert.equal(p.result.status, "Pass");
  assert.equal(g.r.grace.left, 2.5);
});

test("grace is in ESE %: 22 out of 60 is 37%, so it takes 3 of a pool of 3.4", () => {
  // UCOM-301, Nov 2026: CIE 31/60, ESE 22/60. The semester's ESE maximum is 340.
  const courses = [theory("U-1", { cieMax: 60, eseMax: 60 }), theory("U-2"), theory("U-3", { eseMax: 60 }), theory("U-4", { eseMax: 60 }), theory("U-5", { eseMax: 60 })];
  const g = grade(courses, [["U-1", 31, 22], ["U-2", 40, 75], ["U-3", 40, 35], ["U-4", 40, 35], ["U-5", 40, 38]]);
  const p = g.paper("U-1");
  assert.deepEqual([g.r.grace.pool, g.r.grace.used, g.r.grace.left], [3.4, 3, 0.4]);
  assert.deepEqual([p.grace.kind, p.grace.unit, p.grace.marks, p.grace.fromPct, p.grace.toPct], ["ESE", "points", 3, 37, 40]);
  assert.deepEqual([p.eseRaw, p.result.eseComptPct, p.result.combPct, p.result.combNP, p.result.status], [22, 40, 46, 5, "Pass"]);
  assert.match(g.codes(EXCEPTION.GRACE_APPLIED)[0].message, /Graced \+3 points on U-1: ESE 37% to 40%/);
});

test("ESE 22/60 and 23/60 need 3 + 2 points, which a pool of 3.4 does not cover", () => {
  const courses = [theory("U-1", { cieMax: 60, eseMax: 60 }), theory("U-2", { cieMax: 60, eseMax: 60 }), theory("U-3"), theory("U-4", { eseMax: 60 }), theory("U-5", { eseMax: 60 })];
  const g = grade(courses, [["U-1", 31, 22], ["U-2", 31, 23], ["U-3", 40, 75], ["U-4", 40, 35], ["U-5", 40, 35]]);
  assert.equal(g.paper("U-1").grace.marks, 3);
  assert.equal(g.paper("U-2").grace, undefined);
  assert.equal(g.paper("U-2").result.status, "Fails");
});

test("the range is on the rounded ESE %: 36.25% is 36 and is not graced", () => {
  const others = ["A-2", "A-3", "A-4", "A-5"];
  const p = grade([theory("A-1", { eseMax: 80 }), ...others.map(c => theory(c))], [["A-1", 30, 29], ...others.map(c => [c, 40, 70])]).paper("A-1");
  assert.deepEqual([p.grace, p.result.eseComptPct, p.result.status], [undefined, 36, "Fails"]);
});

test("COMB grace: CIE 30, ESE 46 costs the COMB shortfall of 2 and ESE becomes 49, the lowest that passes", () => {
  // ESE 49 gives COMB 39.5, which the sheets round to 40.
  const courses = [theory("A-1", { cieMax: 100 }), theory("A-2")];
  const g = grade(courses, [["A-1", 30, 46], ["A-2", 40, 70]]);
  const p = g.paper("A-1");
  assert.equal(p.grace.kind, "COMB");
  assert.equal(p.grace.marks, 2);
  assert.equal(p.grace.gracedMarks, 49);
  assert.equal(p.result.combPct, 40);
  assert.equal(p.result.eseComptPct, 49);
  assert.equal(p.result.ciePct, 30);
  assert.equal(p.result.status, "Pass");
  assert.equal(g.r.grace.left, 0);
});

test("PG COMB grace: CIE 52, ESE 42 is COMB 47; ESE 47 is the lowest that passes (COMB 49.5, rounded to 50)", () => {
  const pg = { passCategory: 2 };
  const g = grade([theory("M-1", { ...pg, cieMax: 100 }), theory("M-2", pg), theory("M-3", pg), theory("M-4", pg)],
    [["M-1", 52, 42], ["M-2", 40, 70], ["M-3", 40, 70], ["M-4", 40, 70]], { programme: "MSC" });
  const p = g.paper("M-1");
  assert.deepEqual([p.grace.kind, p.grace.marks, p.grace.gracedMarks, p.grace.eseToPct], ["COMB", 3, 47, 47]);
  assert.deepEqual([p.result.eseComptPct, p.result.combPct, p.result.status], [47, 50, "Pass"]);
  assert.equal(g.r.grace.left, 1);
});

test("COMB grace with an unusual weightage still lands on the pass mark", () => {
  const g = grade([theory("A-1", { cieMax: 100, cieWeight: 0.3, eseWeight: 0.7 }), theory("A-2", { cieWeight: 0.3, eseWeight: 0.7, eseMax: 300 })], [["A-1", 30, 41], ["A-2", 40, 70]]);
  const p = g.paper("A-1");
  assert.equal(p.grace.kind, "COMB");
  assert.equal(p.result.combPct, 40);
  assert.equal(p.result.status, "Pass");
  assert.equal(p.result.ciePct, 30);
});

test("rule 7: no ESE grace if COMB would still fail", () => {
  const g = grade([theory("A-1", { cieMax: 100 }), theory("A-2")], [["A-1", 30, 38], ["A-2", 40, 70]]);
  const p = g.paper("A-1");
  assert.equal(p.result.combPct, 34);
  assert.equal(p.grace, undefined);
  assert.equal(p.result.status, "Fails");
  assert.equal(p.result.eseComptPct, 38);
  assert.equal(g.r.grace.used, 0);
});

test("rule 6: a paper takes one kind of grace", () => {
  // ESE 38 and COMB 39: ESE grace alone carries COMB to 40.
  const g = grade([theory("A-1", { cieMax: 100 }), theory("A-2")], [["A-1", 40, 38], ["A-2", 40, 70]]);
  const p = g.paper("A-1");
  assert.equal(p.grace.kind, "ESE");
  assert.equal(p.grace.marks, 2);
  assert.equal(p.result.combPct, 40);
  assert.equal(g.r.grace.used, 2);
});

test("policy I-6: COMB grace does not rescue a paper whose ESE also fails", () => {
  // ESE 38 needs 2, COMB 39 needs 1, pool 1.
  const g = grade([theory("A-1", { cieMax: 100 })], [["A-1", 40, 38]]);
  assert.equal(g.paper("A-1").grace, undefined);
  assert.equal(g.paper("A-1").result.status, "Fails");
  assert.equal(g.codes(EXCEPTION.GRACE_NOT_AVAILABLE)[0].details.needed, 2);
  // ESE 38 and CIE 38: ESE grace leaves COMB at 39, so neither kind applies, whatever the pool.
  const others = ["A-2", "A-3", "A-4", "A-5"];
  const both = grade([theory("A-1", { cieMax: 100 }), ...others.map(c => theory(c))], [["A-1", 38, 38], ...others.map(c => [c, 40, 70])]);
  assert.equal(both.paper("A-1").grace, undefined);
  assert.equal(both.paper("A-1").result.status, "Fails");
  assert.equal(both.codes(EXCEPTION.GRACE_NOT_AVAILABLE).length, 0);
});

test("the policy's I-4 table holds when UCOM-503 is short on COMB too: it fails and UCOM-504 is graced", () => {
  const codes = ["UCOM-501", "UCOM-502", "UCOM-503", "UCOM-504", "UCOM-505"], ese = [39, 37, 38, 39, 77];
  const g = grade(codes.map(c => theory(c, { cieMax: 100 })), codes.map((c, i) => [c, i === 2 ? 40 : 60, ese[i]]));
  assert.deepEqual(codes.map(c => [g.paper(c).grace?.marks ?? null, g.paper(c).result.status]), [[1, "Pass"], [3, "Pass"], [null, "Fails"], [1, "Pass"], [null, "Pass"]]);
});

test("COMB that already rounds to its pass mark takes no COMB grace: only the ESE is short", () => {
  // CIE 41, ESE 38: COMB 39.5 is 40. The ESE needs 2, and the pool of 1 does not cover it.
  const short = grade([theory("A-1", { cieMax: 100 })], [["A-1", 41, 38]]);
  assert.equal(short.paper("A-1").result.combPct, 40);
  assert.equal(short.paper("A-1").grace, undefined);
  assert.equal(short.paper("A-1").result.status, "Fails");
  assert.equal(short.codes(EXCEPTION.GRACE_NOT_AVAILABLE)[0].details.needed, 2);
  const p = grade([theory("A-1", { cieMax: 100 }), theory("A-2")], [["A-1", 41, 38], ["A-2", 40, 70]]).paper("A-1");
  assert.deepEqual([p.grace.kind, p.grace.marks, p.result.status], ["ESE", 2, "Pass"]);
});

test("a paper still failing on ESE is not graced through COMB", () => {
  const g = grade([theory("A-1", { cieMax: 100 }), theory("A-2")], [["A-1", 46, 30], ["A-2", 40, 70]]);
  const p = g.paper("A-1");
  assert.equal(p.result.combPct, 38);
  assert.equal(p.grace, undefined);
  assert.equal(p.result.status, "Fails");
});

test("COMB grace does not lift an ESE more than 3 below its pass mark", () => {
  // CIE 28/70 (40%), ESE 34: COMB 37 is in range, but the ESE is 6 short of 40, so the paper stays failed.
  const g = grade([theory("A-1", { cieMax: 70 }), theory("A-2")], [["A-1", 28, 34], ["A-2", 40, 70]]);
  const p = g.paper("A-1");
  assert.equal(p.result.combPct, 37);
  assert.equal(p.grace, undefined);
  assert.equal(p.result.status, "Fails");
  // ESE 37 (3 short) with the same CIE is still graced.
  const others = ["A-2", "A-3", "A-4", "A-5"];   // five papers out of 100: a pool of 5
  const ok = grade([theory("A-1", { cieMax: 70 }), ...others.map(c => theory(c))], [["A-1", 28, 37], ...others.map(c => [c, 40, 70])]).paper("A-1");
  assert.equal(ok.result.status, "Pass");
});

test("the range is the policy's > 36% and < 40%: 36% and 40% are not graced, 36.5% and 37% are", () => {
  const go = ese => grade([theory("A-1"), theory("A-2"), theory("A-3"), theory("A-4"), theory("A-5")],
    [["A-1", 30, ese], ["A-2", 40, 70], ["A-3", 40, 70], ["A-4", 40, 70], ["A-5", 40, 70]]).paper("A-1");
  assert.equal(go(36).grace, undefined);
  assert.equal(go(36).result.status, "Fails");
  assert.equal(go(40).grace, undefined);
  assert.equal(go(40).result.status, "Pass");
  assert.equal(go(37).grace.marks, 3);
  assert.equal(go(36.5).grace.marks, 3);   // the sheets show 37
});

test("the shortfall is on the rounded percentage: 36.5 shows as 37 and costs 3", () => {
  const g = grade([theory("A-1"), theory("A-2"), theory("A-3")], [["A-1", 30, 36.5], ["A-2", 40, 70], ["A-3", 40, 70]]);
  const p = g.paper("A-1");
  assert.deepEqual([p.grace.marks, p.grace.fromPct, p.grace.gracedMarks, p.result.status], [3, 37, 40, "Pass"]);
  assert.equal(g.r.grace.left, 0);
});

test("COMB grace also costs percentage points: 2 points on an ESE out of 75 cost 2", () => {
  // CIE 30/100 and ESE 34/75 (45%) at 50/50: COMB 38, 2 points short of 40. ESE 49% gives COMB 39.5, shown as 40.
  const g = grade([theory("A-1", { cieMax: 100, eseMax: 75 }), theory("A-2"), theory("A-3")], [["A-1", 30, 34], ["A-2", 40, 70], ["A-3", 40, 70]]);
  const p = g.paper("A-1");
  assert.deepEqual([p.grace.kind, p.grace.marks, p.grace.eseFromPct, p.grace.eseToPct, p.result.combPct, p.result.status], ["COMB", 2, 45, 49, 40, "Pass"]);
  assert.equal(g.r.grace.left, 0.75);
});

test("M.Tech: ESE 35 out of 75 is 46.67%, inside the range at a pass mark of 50; shown as 47, graced 3 points to 50", () => {
  const mt = { passCategory: 3, cieNP: "I-B", eseNP: "I-B", combNP: "I-B" };
  const g = grade([theory("T-1", { ...mt, cieMax: 25, eseMax: 75, cieWeight: 0.25, eseWeight: 0.75 }), theory("T-2", mt), theory("T-3", { ...mt, eseMax: 50 }), theory("T-4", mt)],
    [["T-1", 25, 35], ["T-2", 40, 70], ["T-3", 40, 40], ["T-4", 40, 70]], { programme: "MTECH" });
  assert.equal(g.r.grace.pool, 3.25);
  const p = g.paper("T-1");
  assert.deepEqual([p.grace.kind, p.grace.fromPct, p.grace.marks, p.grace.gracedMarks, p.grace.eseToPct, p.grace.combFromPct], ["ESE", 47, 3, 37.5, 50, 60]);
  assert.deepEqual([p.result.eseComptPct, p.result.combPct, p.result.status], [50, 63, "Pass"]);
  assert.equal(g.r.grace.left, 0.25);
  // 34 out of 75 is 45.33%: below the range.
  const below = grade([theory("T-1", { ...mt, cieMax: 25, eseMax: 75, cieWeight: 0.25, eseWeight: 0.75 }), theory("T-2", mt)], [["T-1", 25, 34], ["T-2", 40, 70]], { programme: "MTECH" });
  assert.equal(below.paper("T-1").grace, undefined);
});

test("only Theory is graced; a Viva counts towards the pool", () => {
  const viva = theory("A-9", { courseType: "--", calcType: 4, cieMax: 0, cieWeight: 0, eseWeight: 1, eseMax: 100 });
  const practical = theory("A-8", { courseType: "Practicals" });
  const g = grade([theory("A-1"), practical, viva], [["A-1", 40, 70], ["A-8", 30, 38], ["A-9", null, 38]]);
  assert.equal(g.r.grace.pool, 3);
  assert.equal(g.paper("A-8").grace, undefined);
  assert.equal(g.paper("A-9").grace, undefined);
  assert.equal(g.paper("A-8").result.status, "Fails");
  assert.equal(g.codes(EXCEPTION.GRACE_NO_COURSE_TYPE).length, 0);
});

test("an ESE-only Theory paper is graced on ESE", () => {
  const paper = theory("A-1", { calcType: 4, cieMax: 0, cieWeight: 0, eseWeight: 1 });
  const g = grade([paper, theory("A-2")], [["A-1", null, 38], ["A-2", 40, 70]]);
  assert.equal(g.paper("A-1").grace.kind, "ESE");
  assert.equal(g.paper("A-1").result.status, "Pass");
  assert.equal(g.paper("A-1").result.combPct, 40);
});

test("a blank Course Type is flagged rather than quietly left to fail", () => {
  const g = grade([theory("A-1", { courseType: "" }), theory("A-2")], [["A-1", 30, 38], ["A-2", 40, 70]]);
  assert.equal(g.paper("A-1").grace, undefined);
  const w = g.codes(EXCEPTION.GRACE_NO_COURSE_TYPE);
  assert.equal(w.length, 1);
  assert.equal(w[0].severity, "warn");
  assert.equal(w[0].paperCode, "A-1");
});

test("absent and pending papers are never graced", () => {
  const absent = grade([theory("A-1"), theory("A-2")], [["A-1", 30, "A"], ["A-2", 40, 70]]);
  assert.equal(absent.paper("A-1").grace, undefined);
  assert.equal(absent.paper("A-1").result.status, "Absent");
  const pending = grade([theory("A-1"), theory("A-2")], [["A-1", 30, null], ["A-2", 40, 70]]);
  assert.equal(pending.paper("A-1").grace, undefined);
  assert.equal(pending.paper("A-1").result.status, "Pending");
});

test("PG: COMB 48 graced to 50 at pass category 2", () => {
  const pg = { passCategory: 2 };
  const g = grade([theory("M-1", { ...pg, cieMax: 100 }), theory("M-2", pg), theory("M-3", pg)], [["M-1", 50, 46], ["M-2", 40, 70], ["M-3", 40, 70]], { programme: "MSC" });
  const p = g.paper("M-1");
  assert.equal(p.grace.kind, "COMB");
  assert.equal(p.grace.marks, 2);
  assert.equal(p.result.combPct, 50);
  assert.equal(p.result.status, "Pass");
  // ESE 46 to 49: the average of E1 and E2 rises by 3, so E1 by 6.
  assert.match(g.codes(EXCEPTION.GRACE_APPLIED)[0].message, /Add 6 marks to E1, twice the 3 marks the ESE average/);
  assert.match(g.codes(EXCEPTION.GRACE_APPLIED)[0].message, /on TEB instead, so that the final ESE rises by 3 marks/);
});

test("PG: the E1 note is in marks, not points: ESE 35 out of 75 rises 2.5 to 37.5, so E1 takes 5", () => {
  const mt = { passCategory: 3, cieNP: "I-B", eseNP: "I-B", combNP: "I-B" };
  const g = grade([theory("T-1", { ...mt, cieMax: 25, eseMax: 75, cieWeight: 0.25, eseWeight: 0.75 }), ...["T-2", "T-3", "T-4"].map(c => theory(c, mt))],
    [["T-1", 25, 35], ...["T-2", "T-3", "T-4"].map(c => [c, 40, 70])], { programme: "MTECH" });
  assert.equal(g.paper("T-1").grace.marks, 3);
  assert.match(g.codes(EXCEPTION.GRACE_APPLIED)[0].message, /Add 5 marks to E1, twice the 2\.5 marks/);
});

test("PG: COMB 46 is outside the range at a pass mark of 50", () => {
  const pg = { passCategory: 2 };
  const g = grade([theory("M-1", { ...pg, cieMax: 100 }), theory("M-2", pg), theory("M-3", pg)], [["M-1", 50, 42], ["M-2", 40, 70], ["M-3", 40, 70]], { programme: "MSC" });
  assert.equal(g.paper("M-1").result.combPct, 46);
  assert.equal(g.paper("M-1").grace, undefined);
});

test("M.Tech: ESE 47 graced to 50 on table I-B", () => {
  const mt = { passCategory: 3, cieNP: "I-B", eseNP: "I-B", combNP: "I-B" };
  const g = grade([theory("T-1", mt), theory("T-2", mt), theory("T-3", mt)], [["T-1", 35, 47], ["T-2", 40, 70], ["T-3", 40, 70]], { programme: "MTECH" });
  const p = g.paper("T-1");
  assert.equal(p.grace.kind, "ESE");
  assert.equal(p.grace.marks, 3);
  assert.equal(p.result.eseComptPct, 50);
  assert.equal(p.result.status, "Pass");
});

test("UG messages do not mention E1", () => {
  const g = grade([theory("A-1"), theory("A-2")], [["A-1", 30, 39], ["A-2", 40, 70]]);
  assert.doesNotMatch(g.codes(EXCEPTION.GRACE_APPLIED)[0].message, /E1/);
});

test("graced papers survive storage; ungraced papers are stored as before", () => {
  const g = grade([theory("A-1"), theory("A-2")], [["A-1", 30, 39], ["A-2", 40, 70]]);
  assert.deepEqual(compactPaper(g.paper("A-1")).grace.marks, 1);
  assert.equal("grace" in compactPaper(g.paper("A-2")), false);
});

test("who counts as PG or professional", () => {
  assert.equal(isPostgraduate("MSC-M", 2), true);
  assert.equal(isPostgraduate("MTECH-CS", 3), true);
  assert.equal(isPostgraduate("B.Ed", 1), true);
  assert.equal(isPostgraduate("BEDN", 1), true);
  assert.equal(isPostgraduate("PPHD-CH", 1), true);
  assert.equal(isPostgraduate("BCOM", 1), false);
});

// ── Supplementary ──
const SUPP_COURSES = [theory("UCOM-501"), theory("UCOM-502"), theory("UCOM-503"), theory("UCOM-504"), theory("UCOM-505")];
const basePapers = used => SUPP_COURSES.map((c, i) => ({ paperCode: c.code, course: c, overrides: null, ...(i === 0 && used ? { grace: { marks: used } } : {}) }));

test("supplementary budgets: UG first attempt, UG second, PG first", () => {
  assert.equal(gracePoolOf(basePapers(0)), 5);
  assert.deepEqual(supplementaryGrace({ basePapers: basePapers(3), postgraduate: false, attempt: 1 }), { pool: 5, usedBefore: 3, available: 2, attempt: 1, terminal: false });
  assert.deepEqual(supplementaryGrace({ basePapers: basePapers(5), postgraduate: false, attempt: 1 }), { pool: 5, usedBefore: 5, available: 0, attempt: 1, terminal: false });
  assert.deepEqual(supplementaryGrace({ basePapers: basePapers(5), postgraduate: false, attempt: 2 }), { pool: 5, usedBefore: 0, available: 5, attempt: 2, terminal: true });
  assert.deepEqual(supplementaryGrace({ basePapers: basePapers(5), postgraduate: true, attempt: 1 }), { pool: 5, usedBefore: 0, available: 5, attempt: 1, terminal: true });
});

const suppRun = (ese, used, { attempt = 1, postgraduate = false } = {}) => {
  const budget = supplementaryGrace({ basePapers: basePapers(used), postgraduate, attempt });
  return grade(SUPP_COURSES, [["UCOM-503", 30, ese]], { gracePool: () => budget, policy: { ...POLICY.DEFAULT, expectFromCmf: false } });
};

test("UG S1: uses what the regular exam left", () => {
  const g = suppRun(38, 3);
  assert.equal(g.paper("UCOM-503").grace.marks, 2);
  assert.equal(g.paper("UCOM-503").result.status, "Pass");
  assert.equal(g.r.grace.used, 2);
  assert.equal(g.r.grace.left, 0);
  assert.equal(g.r.grace.usedBefore, 3);
  assert.equal(g.r.grace.pool, 5);
});

test("UG S1: an exhausted pool means no grace and borderline papers fail", () => {
  const g = suppRun(39, 5);
  assert.equal(g.paper("UCOM-503").grace, undefined);
  assert.equal(g.paper("UCOM-503").result.status, "Fails");
  assert.equal(g.codes(EXCEPTION.GRACE_NOT_AVAILABLE).length, 1);
  assert.match(g.codes(EXCEPTION.GRACE_NOT_AVAILABLE)[0].message, /needs 1 grace point, but none of the pool of 5 is left/);
});

test("UG S2 and PG S1 get a fresh pool", () => {
  for (const opts of [{ attempt: 2 }, { attempt: 1, postgraduate: true }]) {
    const g = suppRun(37, 5, opts);
    assert.equal(g.paper("UCOM-503").grace.marks, 3);
    assert.equal(g.r.grace.terminal, true);
    assert.equal(g.r.grace.left, 2);
  }
});

test("no regular result: no budget, no grace", () => {
  const g = grade(SUPP_COURSES, [["UCOM-503", 30, 39]], { gracePool: () => null, policy: { ...POLICY.DEFAULT, expectFromCmf: false } });
  assert.equal(g.paper("UCOM-503").grace, undefined);
  assert.equal(g.r.grace.pool, 0);
});

test("merging a supplementary keeps graced papers from both exams, and the budget", () => {
  const reg = grade(SUPP_COURSES, [["UCOM-501", 30, 39], ["UCOM-502", 30, 30], ["UCOM-503", 40, 70], ["UCOM-504", 40, 70], ["UCOM-505", 40, 70]]);
  assert.equal(reg.paper("UCOM-501").grace.marks, 1);
  const stored = reg.r.papers.map(compactPaper);
  const base = new Map([["S1", { sessionId: "base", runId: "r", digest: "d", batchKey: reg.r.batchKey, sumCredits: reg.r.sumCredits, publishedGPA: reg.r.publishedGPA, papers: stored }]]);
  const budget = supplementaryGrace({ basePapers: stored, postgraduate: false, attempt: 1 });
  assert.equal(budget.available, 4);
  const supp = grade(SUPP_COURSES, [["UCOM-502", 30, 38]], { gracePool: () => budget, policy: { ...POLICY.DEFAULT, expectFromCmf: false } });
  const merged = mergeSupplementary({ supp: supp.out, base, students: supp.students, reference: supp.reference }).results[0];
  assert.equal(merged.state, STUDENT_STATE.RESULT);
  assert.equal(merged.papers.find(p => p.paperCode === "UCOM-501").grace.marks, 1);
  assert.equal(merged.papers.find(p => p.paperCode === "UCOM-501").origin, "base");
  assert.equal(merged.papers.find(p => p.paperCode === "UCOM-502").grace.marks, 2);
  assert.equal(merged.papers.find(p => p.paperCode === "UCOM-502").origin, "supp");
  assert.equal(merged.grace.left, 2);
  assert.equal(merged.publishedGPA > 0, true);
});
