# WebOS Police Records

Open **Apps → Public Safety → Police Records** on the paired training desktop. Officers can open reports from Dispatch or accept a walk-in, save and reopen drafts, record parties and property, and submit for review. Supervisors return or approve a submitted revision. The originating officer can add a supplement after approval. The records clerk prepares a public extract and can save it as a TXT in the WebOS Files workspace.

The entry module exports the desktop v2 mount function. The paired assembly supplies the shared workspace client and stylesheet. The Python handler runs within the Dispatch service's authenticated exercise transaction. The PostgreSQL migration follows Dispatch's schema. [Installation, native source integration, and browser reproduction](https://github.com/CC-David-CC/police-dispatch)

## Named agency records

An officer can start a call-linked report from an assignment or a field incident that officer opened. Each named officer sees their own cases and cases for evidence they currently hold. The originating officer registers an item with a unique case label. The current custodian can transfer that item to another named officer in the same agency. Each custody entry records the actor, receiving officer, time, and transfer note.

After a supervisor approves the case, a named clerk can choose an accepted intake linked to its call, redact the public extract and prepare it for review. Publishing sends the exact reviewed extract to the selected intake. Consulted photos remain internal. A case amendment invalidates pending drafts and preserves issued releases. Existing exercises with legacy seat codes retain the training release workflow.

Apply `records_ops.sql` after `schema.sql` and the Public Safety Portal intake migration. Apply `records_ops_grants.psql` to the dedicated service role with `psql -v police_role=...`. Then apply `followup.sql` and `followup_grants.psql` in one transaction. A Records supervisor assigns a case review. The assigned officer sees the instruction in My open follow-ups and records its result there. Completing a task ends the case access granted by that task. Dispatch owns field assignments.

## Fourth normal form review

| Relation | Candidate key used | Fact |
|---|---|---|
| report | Exercise + report number | Title, originating officer and optional originating call. Calls with a report have a unique link. Walk-ins have their own case number. |
| revision | Exercise + report + revision number | One authored, timestamped draft, submission, return, approval, or supplement. A stale revision is rejected. |
| party | Exercise + report + person label + role | One involvement in this fictional case. Names are exercise labels and do not perform cross-case identity matching. |
| property | Exercise + report + item description | One distinct training property description. |
| release | Exercise + report + release ID | Public extract, recipient, clerk, time and exact report revision at release. |
| case_followup | Exercise + report + task ID | One supervisor request to an identified officer, with the time and instruction. |
| case_followup_result | Exercise + report + task ID | One result recorded by the assigned officer with its completion time. |
| evidence_item | Exercise + report + evidence ID | One uniquely labeled item registered to the case. |
| custody_event | Exercise + report + evidence ID + event number | One registration or transfer with actor, resulting custodian, timestamp and note. |
| release_draft | Exercise + report + draft ID | One prospective public extract linked to an approved revision and accepted intake. |
| release_draft_photo | Exercise + report + draft ID + source photo ID | One incident photo consulted while preparing a draft. |
| release_recipient | Exercise + report + release ID | One published release and its immutable draft, which carries the authorized intake. |
| release_photo | Exercise + report + release ID + source photo ID | One incident photo consulted for that particular release. Its original Files revision belongs to Help Desk. |

Parties, property, revision history, and photos consulted vary independently. Each occupies its own relation. A public export contains only the clerk-approved extract. Original narratives, photo contents and storage references stay out of the exported bytes.

## Qualification

The paired desktop test exercises draft reopening, returned corrections, approval, supplements, text selection and redaction. It saves the released file through the real Files picker, checks its bytes, and opens it through Files. The database test covers walk-ins, stale edits, denied premature releases, linked-report retries, and the original release reference after a supplement. Both run on artificial data.

With the paired schemas loaded in a disposable PostgreSQL database, run
`POLICE_DSN="..." PYTHONPATH=".:../police-dispatch" python tests/qualify_operations.py`.
It verifies append-only custody, role isolation, stale revision handling,
approved-release binding, and legacy compatibility using fictional records.
