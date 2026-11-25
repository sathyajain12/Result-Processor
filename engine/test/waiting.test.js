import { test } from "node:test";
import assert from "node:assert/strict";
import { processSession, POLICY, EXCEPTION, STUDENT_STATE } from "../src/index.js";

// A student short of Sem-Credits only because a paper they take has no marks yet is held for the marks, not withheld.
const IA = [{ ll: 0, np: "Fails" }, { ll: 40, np: 4 }, { ll: 55, np: 6 }, { ll: 75, np: 8 }, { ll: 100, np: 10 }];
const base = { programmes: "BBAH", semester: "VII", calcType: 2, cieMax: 50, eseMax: 50, cieWeight: 0.5, eseWeight: 0.5, courseType: "Theory",
  cieNP: "I-A", eseNP: "I-A", combNP: "I-A", passCategory: 1, weightageCategory: 1, batches: ["2023"] };
const COURSES = [
  { ...base, code: "UBBA-701", baseCode: "UBBA-701", category: "DSC", credits: 4 },
  // The CMF lists the elective under a longer code because the code repeats; the SMF names it by its own code.
  { ...base, code: "UBBA-703(imb26_mg236)-Arts-Sem-VII-IDM", baseCode: "UBBA-703(imb26_mg236)", category: "IDM", credits: 4 },
  { ...base, code: "UBBA-703(noc25_mg13)-Arts-Sem-VII-IDM", baseCode: "UBBA-703(noc25_mg13)", category: "IDM", credits: 4 }
];
const reference = { courses: COURSES, npTables: { "I-A": IA }, weightage: { 1: { cie: 0.5, ese: 0.5 } },
  gradeTables: { "II-A": [{ ll: 0, ul: 10, lg: "P", qa: "Pass" }] }, programmes: { BBAH: { gradeTable: "II-A", passCategory: 1 } } };

function run({ semCredits = 8, electives = ["UBBA-703(imb26_mg236)"], marks = [["UBBA-701", 40, 40]] } = {}) {
  const student = { regdNo: "S1", name: "S1", programme: "BBAH", semester: "VII", batch: "2023", semCredits, electives };
  const out = processSession({
    reference, students: { S1: student }, policy: POLICY.DEFAULT,
    cie: marks.map(([paperCode, cie]) => ({ regdNo: "S1", paperCode, raw: cie })),
    ese: marks.map(([paperCode, , ese]) => ({ regdNo: "S1", paperCode, raw: ese }))
  });
  return { r: out.results[0], codes: c => out.exceptions.filter(e => e.code === c) };
}

test("Elective with no marks yet: held, waiting for that paper, not withheld for credits", () => {
  const { r, codes } = run();
  assert.equal(r.state, STUDENT_STATE.HELD);
  assert.equal(r.releasable, false);
  assert.equal(codes(EXCEPTION.CREDIT_MISMATCH).length, 0);
  const missing = codes(EXCEPTION.MARK_MISSING).filter(e => e.regdNo === "S1");
  assert.deepEqual(missing.map(e => e.paperCode), ["UBBA-703(imb26_mg236)"]);
  assert.match(missing[0].message, /^UBBA-703\(imb26_mg236\): no marks received yet \(4 credits\)/);
  assert.match(r.reasons[0], /Marks not received yet for UBBA-703\(imb26_mg236\) \(4 credits\)/);
  // The other option is not the student's, so it is not expected from them.
  assert.ok(!missing.some(e => e.paperCode.includes("noc25_mg13")));
  // Nobody in the batch has marks for it yet, so the batch is told too (Rule 1B).
  assert.equal(codes(EXCEPTION.COURSE_NOT_RECEIVED).length, 1);
});

test("Once the elective's marks arrive the credits match and the result is ready", () => {
  const { r, codes } = run({ marks: [["UBBA-701", 40, 40], ["UBBA-703(imb26_mg236)", 30, 30]] });
  assert.equal(r.state, STUDENT_STATE.RESULT);
  assert.equal(r.sumCredits, 8);
  assert.equal(codes(EXCEPTION.MARK_MISSING).length, 0);
});

test("A real shortfall is still withheld, and says which papers are also waiting", () => {
  const { r, codes } = run({ semCredits: 12 });
  assert.equal(r.state, STUDENT_STATE.WITHHELD);
  const m = codes(EXCEPTION.CREDIT_MISMATCH);
  assert.equal(m.length, 1);
  assert.equal(m[0].message, "Credits 4 do not match SMF semester credits 12 (no marks yet for UBBA-703(imb26_mg236))");
});

test("An elective the student did not choose is not expected from them", () => {
  const { r, codes } = run({ semCredits: 4, electives: [] });
  assert.equal(r.state, STUDENT_STATE.RESULT);
  assert.equal(codes(EXCEPTION.MARK_MISSING).length, 0);
});

// Withheld by the office until the marks arrive.
const withhold = (code, paperCode = null, reason = "exam not yet conducted") => ({ type: "withhold", code, batchKey: "BBAH|VII|2023", regdNo: "S1", paperCode, reason });
function runWith(overrides, { marks = [["UBBA-701", 40, 40]], semCredits = 8 } = {}) {
  const students = Object.fromEntries(["S1", "S2"].map(regdNo => [regdNo, { regdNo, name: regdNo, programme: "BBAH", semester: "VII", batch: "2023", semCredits: regdNo === "S1" ? semCredits : 8, electives: ["UBBA-703(imb26_mg236)"] }]));
  const all = [...marks.map(m => ["S1", ...m]), ["S2", "UBBA-701", 40, 40], ["S2", "UBBA-703(imb26_mg236)", 30, 30]];
  const out = processSession({ reference, students, policy: POLICY.DEFAULT, overrides,
    cie: all.map(([regdNo, paperCode, raw]) => ({ regdNo, paperCode, raw })), ese: all.map(([regdNo, paperCode, , raw]) => ({ regdNo, paperCode, raw })) });
  return { out, r: out.results.find(x => x.regdNo === "S1"), batch: out.batches[0], issue: c => out.exceptions.find(e => e.code === c && e.regdNo === "S1") };
}
const PAPER = "UBBA-703(imb26_mg236)";

test("Withheld until a paper's marks arrive: withheld, not pending, with no grade shown, and the issue is only a note", () => {
  const before = runWith([]);
  assert.deepEqual([before.r.state, before.batch.held, before.batch.withheld], [STUDENT_STATE.HELD, 1, 0]);
  const { r, batch, issue } = runWith([withhold("MARK_MISSING", PAPER)]);
  assert.equal(r.state, STUDENT_STATE.WITHHELD);
  assert.deepEqual([r.releasable, r.blocking, r.publishedGPA, r.letterGrade], [false, 0, null, ""]);
  assert.equal(r.reasons[0], `Withheld until the marks for ${PAPER} are received: exam not yet conducted`);
  assert.deepEqual([issue("MARK_MISSING").severity, issue("MARK_MISSING").details.withheld], ["info", true]);
  assert.deepEqual([batch.ready, batch.held, batch.withheld, batch.blocking], [1, 0, 1, 0]);   // the other student can go ahead
});

test("Once the marks arrive the withhold lapses by itself", () => {
  const { r, issue } = runWith([withhold("MARK_MISSING", PAPER)], { marks: [["UBBA-701", 40, 40], [PAPER, 30, 30]] });
  assert.deepEqual([r.state, r.releasable, issue("MARK_MISSING")], [STUDENT_STATE.RESULT, true, undefined]);
});

test("A withhold is for its own paper and student only", () => {
  assert.equal(runWith([withhold("MARK_MISSING", "OTHER-1")]).r.state, STUDENT_STATE.HELD);
  assert.equal(runWith([{ ...withhold("MARK_MISSING", PAPER), regdNo: "S9" }]).r.state, STUDENT_STATE.HELD);
});

test("Withheld for credits that do not match: the issue no longer blocks", () => {
  const { r, batch, issue } = runWith([withhold("CREDIT_MISMATCH")], { semCredits: 12 });
  assert.deepEqual([r.state, r.blocking, issue("CREDIT_MISMATCH").severity, batch.blocking], [STUDENT_STATE.WITHHELD, 0, "info", 0]);
  assert.equal(r.reasons[0], "Withheld until the credits match: exam not yet conducted");
});

test("Accepting missing marks clears the issue but never releases a result without them", () => {
  const accept = { ...withhold("MARK_MISSING", PAPER), type: "accept" };
  const { r, issue } = runWith([accept]);
  assert.deepEqual([issue("MARK_MISSING").accepted, r.blocking, r.state, r.releasable], [true, 0, STUDENT_STATE.HELD, false]);
  // The batch key has to be the issue's own: the student page used to send only the programme, and the accept did nothing.
  assert.equal(runWith([{ ...accept, batchKey: "BBAH" }]).issue("MARK_MISSING").accepted, false);
});

test("Withholding is only for marks that are not in: for any other issue it does nothing", () => {
  assert.equal(runWith([withhold("MARK_LOW", "UBBA-701")]).r.state, STUDENT_STATE.HELD);
});
