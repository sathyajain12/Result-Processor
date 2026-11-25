-- A Marks Statement can be graded out of its own maximum instead of the course's: one campus writes the paper out of 60
-- where the course is out of 100. own_max says so; fetched_max is the maximum the stored marks were fetched with, set only
-- when the sheet's marks and percentages agree with it, so marks fetched earlier are not regraded.
ALTER TABLE marksheets ADD COLUMN own_max INTEGER NOT NULL DEFAULT 0;
ALTER TABLE marksheets ADD COLUMN fetched_max REAL;

-- November 2026: UENG-101 ESE, Brindavan campus only.
UPDATE marksheets SET own_max = 1 WHERE session_id = 'november-2026-nov-2026-ese'
  AND key = 'ESE|BRN|19HUhXd3LcQ4ee6NCO4AwTqhmj7b1lW_bGyklKE6_Qo4' AND paper_code = 'UENG-101';
