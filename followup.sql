SET search_path=police,pg_catalog;

CREATE TABLE case_followup (
 exercise uuid, report integer, id uuid,
 assigned_by text NOT NULL, assigned_to text NOT NULL,
 instruction text NOT NULL CHECK (length(instruction) BETWEEN 1 AND 4000),
 assigned_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY (exercise,report,id),
 FOREIGN KEY (exercise,report) REFERENCES report,
 FOREIGN KEY (exercise,assigned_by) REFERENCES seat,
 FOREIGN KEY (exercise,assigned_to) REFERENCES seat
);

CREATE TABLE case_followup_result (
 exercise uuid, report integer, id uuid,
 outcome text NOT NULL CHECK (length(outcome) BETWEEN 1 AND 4000),
 completed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY (exercise,report,id),
 FOREIGN KEY (exercise,report,id) REFERENCES case_followup
);

CREATE OR REPLACE VIEW officer_case_access AS
 SELECT exercise,id AS report,officer AS actor FROM report
 UNION
 SELECT exercise,report,custodian AS actor FROM (
   SELECT DISTINCT ON (exercise,report,evidence) exercise,report,custodian
   FROM custody_event ORDER BY exercise,report,evidence,number DESC
 ) latest
 UNION
 SELECT f.exercise,f.report,f.assigned_to FROM case_followup f
 LEFT JOIN case_followup_result r USING(exercise,report,id) WHERE r.id IS NULL;
