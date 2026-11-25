// How many programmes are ready to publish, for the Batches page. A programme in one semester counts once, whatever its
// batches (as one Grade register does). Worked out from the batch counts the page already has: nothing more is read.
//   ready    every student has a result that can be published (withheld students aside)
//   partly   some students have one, others are still pending
//   waiting  no student has one yet
export const PROGRAMME_STATUS = ["ready", "partly", "waiting"];

export const programmeKey = b => `${b.programme}|${b.semester ?? ""}`;

export function programmeStats(batches) {
  const programmes = new Map();
  for (const b of batches) {
    const key = programmeKey(b);
    let p = programmes.get(key);
    if (!p) programmes.set(key, p = { key, programme: b.programme, semester: b.semester, students: 0, releasable: 0, approved: 0, changed: 0, held: 0, withheld: 0 });
    p.students += b.students || 0;
    p.releasable += (b.ready || 0) + (b.approved || 0) + (b.changed || 0);
    for (const k of ["approved", "changed", "held", "withheld"]) p[k] += b[k] || 0;
  }
  const totals = { total: 0, ready: 0, partly: 0, waiting: 0, approved: 0, changed: 0, readyStudents: 0, partlyReady: 0, partlyPending: 0 };
  for (const p of programmes.values()) {
    p.status = p.releasable === 0 ? "waiting" : p.held === 0 ? "ready" : "partly";
    totals.total++;
    totals[p.status]++;
    if (p.status === "ready") {
      totals.readyStudents += p.releasable;
      if (p.approved === p.releasable) totals.approved++;   // approved in full
      if (p.changed) totals.changed++;                      // marks changed after approval: to be approved again
    }
    if (p.status === "partly") { totals.partlyReady += p.releasable; totals.partlyPending += p.held; }
  }
  return { programmes, totals };
}
