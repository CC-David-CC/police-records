# WebOS Police Records

Open **Apps → Public Safety → Police Records** on the paired training desktop. Officers can open reports from Dispatch or accept a walk-in, save and reopen drafts, record parties and property, and submit for review. Supervisors return or approve a submitted revision. The originating officer can add a supplement after approval. The records clerk prepares a public extract and saves it as a TXT in the WebOS Files workspace.

The entry module exports the desktop v2 mount function. The paired assembly supplies the shared workspace client and stylesheet. The Python handler runs within the Dispatch service's authenticated exercise transaction. The PostgreSQL migration follows Dispatch's schema. [Installation, native source integration, and browser reproduction](https://github.com/CC-David-CC/police-dispatch)

## Fourth normal form review

| Relation | Candidate key used | Fact |
|---|---|---|
| report | Exercise + report number | Title, originating officer and optional originating call. Calls with a report have a unique link. Walk-ins have their own case number. |
| revision | Exercise + report + revision number | One authored, timestamped draft, submission, return, approval, or supplement. A stale revision is rejected. |
| party | Exercise + report + person label + role | One involvement in this fictional case. Names are exercise labels and do not perform cross-case identity matching. |
| property | Exercise + report + item description | One distinct training property description. |
| release | Exercise + report + release ID | Public extract, recipient, clerk, time and exact report revision at release. |
| release_photo | Exercise + report + release ID + source photo ID | One incident photo consulted for that particular release. Its original Files revision belongs to Help Desk. |

Parties, property, revision history, and photos consulted vary independently. Each occupies its own relation. A public export contains only the clerk-approved extract. Original narratives, photo contents and storage references stay out of the exported bytes.

## Qualification

The paired desktop test exercises draft reopening, returned corrections, approval, supplements, text selection and redaction. It saves the released file through the real Files picker, checks its bytes, and opens it through Files. The database test covers walk-ins, stale edits, denied premature releases, linked-report retries, and the original release reference after a supplement. Both run on artificial data.
