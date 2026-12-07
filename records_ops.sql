-- Apply after the original records schema and the resident-intake migration.
SET search_path TO police, pg_catalog;

CREATE TABLE evidence_item (
 exercise uuid, report integer, id uuid DEFAULT gen_random_uuid(),
 label text NOT NULL CHECK (length(label) BETWEEN 1 AND 120),
 description text NOT NULL CHECK (length(description) BETWEEN 1 AND 4000),
 PRIMARY KEY (exercise,report,id), UNIQUE (exercise,report,label),
 FOREIGN KEY (exercise,report) REFERENCES report
);

CREATE TABLE custody_event (
 exercise uuid, report integer, evidence uuid, number integer,
 actor text NOT NULL, custodian text NOT NULL,
 at timestamptz NOT NULL DEFAULT clock_timestamp(),
 kind text NOT NULL CHECK (kind IN ('Registered','Transferred')),
 note text NOT NULL CHECK (length(note) <= 4000),
 PRIMARY KEY (exercise,report,evidence,number),
 FOREIGN KEY (exercise,report,evidence) REFERENCES evidence_item,
 FOREIGN KEY (exercise,actor) REFERENCES seat,
 FOREIGN KEY (exercise,custodian) REFERENCES seat,
 CHECK ((kind='Registered' AND number=1 AND actor=custodian) OR
        (kind='Transferred' AND number>1 AND actor<>custodian))
);

CREATE TABLE release_draft (
 exercise uuid, report integer, id uuid DEFAULT gen_random_uuid(),
 revision integer NOT NULL, case_version integer NOT NULL,
 intake uuid NOT NULL, actor text NOT NULL,
 at timestamptz NOT NULL DEFAULT clock_timestamp(),
 public_text text NOT NULL CHECK (length(public_text) BETWEEN 1 AND 4000),
 PRIMARY KEY(exercise,report,id),
 FOREIGN KEY(exercise,report,revision) REFERENCES revision,
 FOREIGN KEY(exercise,report,case_version) REFERENCES revision,
 FOREIGN KEY(exercise,actor) REFERENCES seat,
 FOREIGN KEY(exercise,intake) REFERENCES intake(exercise,id)
);

CREATE TABLE release_draft_photo (
 exercise uuid, report integer, draft uuid, photo uuid REFERENCES webos_helpdesk.incident_photo(id),
 PRIMARY KEY(exercise,report,draft,photo),
 FOREIGN KEY(exercise,report,draft) REFERENCES release_draft
);

CREATE TABLE release_recipient (
 exercise uuid, report integer, release uuid, draft uuid NOT NULL,
 PRIMARY KEY(exercise,report,release), UNIQUE(exercise,report,draft),
 FOREIGN KEY(exercise,report,release) REFERENCES release,
 FOREIGN KEY(exercise,report,draft) REFERENCES release_draft
);

CREATE VIEW officer_case_access AS
 SELECT exercise,id AS report,officer AS actor FROM report
 UNION
 SELECT exercise,report,custodian AS actor FROM (
   SELECT DISTINCT ON (exercise,report,evidence) exercise,report,custodian
   FROM custody_event ORDER BY exercise,report,evidence,number DESC
 ) latest;

CREATE VIEW case_resident WITH (security_barrier=true) AS
 SELECT r.exercise,r.id AS report,i.id AS intake,i.display_label AS label
 FROM report r JOIN intake i ON (i.exercise,i.call)=(r.exercise,r.call)
 WHERE lower(i.state)='accepted';
