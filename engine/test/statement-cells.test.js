import { test } from "node:test";
import assert from "node:assert/strict";
import { statementCells } from "../../app/functions/_lib/marksheets.js";

const at = (sheetId, row, col) => ({ sheetId, startRowIndex: row, startColumnIndex: col });
const tab = (sheetId, title) => ({ properties: { sheetId, title } });
const PLAIN = [["marksStatementRegdNoStart", at(0, 5, 2)], ["totalMarks", at(0, 5, 80)], ["validationCell", at(0, 4, 87)], ["paperCode", at(7, 1, 1)]];
const layout = (tabs, extra = []) => ({ sheets: tabs, namedRanges: [...PLAIN, ...extra].map(([name, range]) => ({ name, range })) });
const ORIGINAL = tab(0, "Original Marks Statement"), REDONE = tab(9, "Marks Statement"), INFO = tab(7, "Paper"), REDONE_2 = tab(5, "MarksStatement");

test("Redone statement: the Marks Statement tab's own named cells are used", () => {
  const cell = statementCells(layout([ORIGINAL, REDONE, INFO], [["'Marks Statement'!totalMarks", at(9, 5, 82)], ["'Marks Statement'!marksStatementRegdNoStart", at(9, 6, 2)]]));
  assert.deepEqual([cell("totalMarks"), cell("marksStatementRegdNoStart")], [at(9, 5, 82), at(9, 6, 2)]);
});

test("Redone statement: without its own names, the same place on the Marks Statement tab", () => {
  const cell = statementCells(layout([ORIGINAL, REDONE, INFO]));
  assert.deepEqual([cell("totalMarks"), cell("validationCell")], [at(9, 5, 80), at(9, 4, 87)]);
  assert.deepEqual(cell("paperCode"), at(7, 1, 1));   // kept on a tab of its own, so shared
  assert.equal(cell("nothing"), null);
});

test("Redone statement: the tabs are found whatever their capitals, spaces or order", () => {
  const cell = statementCells(layout([tab(9, " MARKS  statement "), tab(0, "original marks statement ")]));
  assert.equal(cell("totalMarks").sheetId, 9);
});

test("Redone statement: some plain names already on the new tab, the rest still on the original", () => {
  const cell = statementCells({ sheets: [ORIGINAL, REDONE], namedRanges: [["marksStatementRegdNoStart", at(9, 5, 2)], ["totalMarks", at(9, 5, 80)], ["validationCell", at(0, 4, 87)]].map(([name, range]) => ({ name, range })) });
  assert.deepEqual([cell("marksStatementRegdNoStart"), cell("totalMarks"), cell("validationCell")], [at(9, 5, 2), at(9, 5, 80), at(9, 4, 87)]);
});

test("Redone statement: a new tab with a longer name is used only when there is no doubt", () => {
  const read = tabs => statementCells(layout(tabs))("totalMarks").sheetId;
  assert.equal(read([ORIGINAL, tab(9, "Marks Statement (60)"), INFO]), 9);
  assert.equal(read([ORIGINAL, tab(9, "Copy of Marks Statement")]), 9);
  assert.equal(read([ORIGINAL, tab(9, "Marks Statement_60"), REDONE_2]), 5);                        // the exact name wins
  assert.equal(read([ORIGINAL, tab(9, "Marks Statement A"), tab(8, "Marks Statement B")]), 0);      // two, so left alone
});

test("Any other file is read by its plain names, as before", () => {
  for (const tabs of [[tab(0, "Marks Statement"), tab(9, "Copy of Marks Statement"), INFO], [ORIGINAL, INFO], [tab(0, "Marks"), REDONE], [tab(0, "Marks Statement"), tab(9, "Original Marks Statement")]]) {
    const cell = statementCells(layout(tabs, [["'Copy of Marks Statement'!totalMarks", at(9, 5, 82)]]));
    assert.deepEqual(PLAIN.map(([n]) => cell(n)), PLAIN.map(([, r]) => r));
  }
  assert.equal(statementCells({})("totalMarks"), null);
});
