CREATE TABLE police.case_vehicle_lookup (
 exercise uuid, report integer, event_id uuid NOT NULL UNIQUE, lookup uuid NOT NULL,
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(exercise,report,lookup), FOREIGN KEY(exercise,report) REFERENCES police.report
);
