import { test } from "node:test";
import assert from "node:assert/strict";
import { programmeStats, programmeKey } from "../../app/shared/programme-stats.js";

const batch = (programme, semester, n, year = "2025") => ({ programme, semester, batch: year, students: 0, ready: 0, approved: 0, changed: 0, held: 0, withheld: 0, ...n });

test("programmes: ready when every student has a result, partly when some are pending, waiting when none has one", () => {
  const { programmes, totals } = programmeStats([
    batch("A", "I", { students: 5, ready: 5 }),
    batch("B", "I", { students: 5, ready: 3, held: 2 }),
    batch("C", "I", { students: 5, held: 5 })
  ]);
  assert.deepEqual([...programmes.values()].map(p => p.status), ["ready", "partly", "waiting"]);
  assert.deepEqual([totals.total, totals.ready, totals.partly, totals.waiting], [3, 1, 1, 1]);
  assert.deepEqual([totals.readyStudents, totals.partlyReady, totals.partlyPending], [5, 3, 2]);
});

test("a programme in one semester counts once whatever its batches, and is ready only when all of them are", () => {
  const { programmes, totals } = programmeStats([
    batch("M", "III", { students: 1, held: 1 }, "2024"), batch("M", "III", { students: 10, ready: 10 }, "2025"),
    batch("M", "I", { students: 7, ready: 7 }, "2026")
  ]);
  assert.equal(totals.total, 2);
  assert.equal(programmes.get(programmeKey({ programme: "M", semester: "III" })).status, "partly");
  assert.equal(programmes.get("M|I").status, "ready");
});

test("withheld students do not hold a programme back, but a programme with nobody else has nothing to publish", () => {
  const { programmes } = programmeStats([batch("A", "I", { students: 3, ready: 2, withheld: 1 }), batch("B", "I", { students: 1, withheld: 1 })]);
  assert.deepEqual([...programmes.values()].map(p => p.status), ["ready", "waiting"]);
});

test("approved and changed students are still ready; approved counts only programmes approved in full", () => {
  const { totals } = programmeStats([
    batch("A", "I", { students: 4, approved: 4 }), batch("B", "I", { students: 4, approved: 2, ready: 2 }), batch("C", "I", { students: 4, approved: 3, changed: 1 }),
    batch("D", "I", { students: 4, approved: 2, held: 2 })
  ]);
  assert.deepEqual([totals.ready, totals.partly, totals.approved, totals.changed], [3, 1, 1, 1]);
});

test("a batch without a semester (Pre-Ph.D.) is one programme", () => {
  assert.equal(programmeStats([batch("Pre-Ph.D.", "", { students: 3, held: 3 }), batch("Pre-Ph.D.", undefined, { students: 1, held: 1 })]).totals.total, 1);
});
