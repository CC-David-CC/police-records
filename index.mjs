import {
  mountWorkspace,
  choose,
  form,
  table,
  input,
  esc,
} from "./workspace.mjs";
export function mount(host) {
  return mountWorkspace(
    host,
    (s, nav) => {
      if (!s.versions)
        return "<p>Use an officer, supervisor, clerk, or instructor seat to open case records.</p>";
      const officer = s.role === "officer";
      const callChoices = [
        ["", "Walk-in"],
        ...s.calls
          .filter(
            (call) =>
              !s.operationalRecords ||
              s.assignments.some(
                (assignment) =>
                  assignment.call === call.id &&
                  s.units.some(
                    (unit) =>
                      unit.name === assignment.unit && unit.officer === s.actor,
                  ),
              ) ||
              s.timeline.some(
                (event) =>
                  event.call === call.id &&
                  event.actor === s.actor &&
                  event.kind === "Field initiated",
              ),
          )
          .map((c) => [c.id, "Call " + c.id + " · " + c.title]),
      ];
      let html = "<h2>Case records</h2>";
      if (s.operationalRecords && officer) {
        const pending = s.followups.filter(task => task.assigned_to === s.actor && !task.completed_at);
        html += "<h3>My open follow-ups</h3>" + (pending.length
          ? table(["Case", "Requested by", "Next action"], pending.map(task => [task.report, task.assigned_by, task.instruction]))
          : "<p>No open follow-ups.</p>");
      }
      if (officer)
        html +=
          "<h3>My assignments</h3>" +
          table(
            ["Call", "Unit", "Status"],
            s.assignments
              .filter(
                (a) =>
                  s.units.some(
                    (u) => u.name === a.unit && u.officer === s.actor,
                  ) && a.state !== "Cleared",
              )
              .map((a) => [a.call, a.unit, a.state]),
          );
      if (s.role === "supervisor")
        html +=
          "<h3>Review inbox</h3>" +
          table(
            ["Case", "Report", "Officer"],
            s.reports
              .filter(
                (r) =>
                  s.versions.filter((v) => v.report === r.id).at(-1)?.kind ===
                  "Submitted",
              )
              .map((r) => [r.id, r.title, r.officer]),
          );
      if (officer)
        html +=
          "<section data-navigation>" +
          choose("Originating call", "call", callChoices, nav.call || "") +
          "</section>" +
          form("Start report", input("Report title", "title"));
      html +=
        '<section data-navigation><label>Find case or call number<input type="search" name="search" value="' +
        esc(nav.search) +
        '"></label></section>';
      const reports = s.reports.filter(
        (r) =>
          !nav.search ||
          [r.id, r.call].some((v) => String(v) === nav.search) ||
          r.title.toLowerCase().includes(nav.search.toLowerCase()),
      );
      if (!reports.length) return html + "<p>No matching reports.</p>";
      const report =
        reports.find((r) => r.id === Number(nav.report)) || reports.at(-1);
      nav.report = report.id;
      const revisions = s.versions.filter((v) => v.report === report.id),
        latest = revisions.at(-1);
      nav.version = latest.number;
      html +=
        "<section data-navigation>" +
        choose(
          "Case",
          "report",
          reports.map((r) => [
            r.id,
            "#" +
              r.id +
              " " +
              r.title +
              " · " +
              s.versions.filter((v) => v.report === r.id).at(-1).kind,
          ]),
          report.id,
        ) +
        "</section>";
      const call = s.calls.find((x) => x.id === report.call),
        source = s.sources.find((x) => x.id === call?.source);
      if (call)
        html +=
          '<button data-op="navigate" data-app="police-dispatch" data-field="call" data-id="' +
          call.id +
          '">Open dispatch call</button><h3>Dispatch call #' +
          call.id +
          " · " +
          esc(call.title) +
          "</h3>" +
          table(
            ["Actor", "Time", "Action", "Statement / update"],
            s.timeline
              .filter((x) => x.call === call.id)
              .map((x) => [x.caller || x.actor, x.at, x.kind, x.detail]),
          );
      for (const p of (s.incidentPlaces || []).filter(p=>p.report===report.id))
        html += '<p>Reported mapped place · '+esc(p.label+' · '+p.latitude+', '+p.longitude+' · '+p.revision)+'</p>';
      const vehicleLookups = (s.vehicleLookups || []).filter(entry => entry.report === report.id);
      if (vehicleLookups.length) html += '<h3>Vehicle Registry lookups</h3>' +
        table(['Observed plate', 'Incident time', 'Vehicle identification number', 'Registered business', 'Consulted revision', 'Later changes'],
          vehicleLookups.map(entry => [entry.plate,entry.incident_at,entry.vin || 'No match',entry.holder_label,
            entry.revision,entry.changes.join(' · ')]));
      if (source)
        html +=
          "<p>Source · " +
          esc(source.author) +
          " · " +
          esc(source.at) +
          " · " +
          esc(source.statement) +
          "</p>";
      html += table(
        ["Revision", "State", "Author", "Time", "Text"],
        revisions.map((x) => [x.number, x.kind, x.actor, x.at, x.body]),
      );
      html +=
        table(
          ["Party", "Role"],
          s.parties
            .filter((x) => x.report === report.id)
            .map((x) => [x.name, x.role]),
        ) +
        table(
          ["Property"],
          s.items
            .filter((x) => x.report === report.id)
            .map((x) => [x.description]),
        );
      const hidden = (name, value) =>
        '<input type="hidden" name="' +
        esc(name) +
        '" value="' +
        esc(value) +
        '">';
      const options = (s.officers || [])
        .filter((seat) => seat.actor !== s.actor)
        .map((seat) => [seat.actor, seat.actor]);
      if (s.operationalRecords) {
        const tasks = s.followups.filter(task => task.report === report.id);
        if (tasks.length) html += "<h3>Case follow-ups</h3>" + table(
          ["Requested at", "Requested by", "Responsible officer", "Action", "Result", "Completed at"],
          tasks.map(task => [task.assigned_at, task.assigned_by, task.assigned_to, task.instruction,
            task.outcome ?? "Outstanding", task.completed_at]),
        );
        if (s.role === "supervisor") {
          html += form("Assign follow-up", hidden("followup", crypto.randomUUID()) +
            choose("Responsible officer", "assignee", s.officers.map(seat => [seat.actor, seat.actor])) +
            input("Action required", "instruction"));
        }
        const mine = tasks.filter(task => officer && task.assigned_to === s.actor && !task.completed_at);
        if (mine.length) html += form("Complete follow-up",
          choose("Outstanding action", "followup", mine.map(task => [task.id, task.instruction])) +
          input("Result", "outcome"));
      }
      const evidence = (s.evidence || []).filter(
        (item) => item.report === report.id,
      );
      if (officer && report.officer === s.actor)
        html += form(
          "Register evidence",
          input("Evidence label", "label") +
            input("Description", "description"),
        );
      if (evidence.length) html += "<h3>Evidence custody</h3>";
      for (const item of evidence) {
        const history = (s.custody || []).filter(
          (entry) => entry.report === report.id && entry.evidence === item.id,
        );
        const holder = history.at(-1);
        html +=
          "<h4>" +
          esc(item.label) +
          "</h4><p>" +
          esc(item.description) +
          "</p>" +
          table(
            ["Time", "Action", "Recorded by", "Custodian", "Transfer note"],
            history.map((entry) => [
              entry.at,
              entry.kind,
              entry.actor,
              entry.custodian,
              entry.note,
            ]),
          );
        if (officer && holder?.custodian === s.actor && options.length)
          html += form(
            "Transfer evidence",
            hidden("evidence", item.id) +
              hidden("custodyVersion", holder.number) +
              choose("Receiving officer", "custodian", options) +
              input("Transfer note", "note"),
          );
      }
      const text = (label) =>
        "<label>" +
        label +
        '<textarea required maxlength="4000" name="body"></textarea></label>';
      if (
        officer &&
        report.officer === s.actor &&
        ["Draft", "Returned"].includes(latest.kind)
      ) {
        html +=
          form("Party", input("Person", "name") + input("Role", "partyRole")) +
          form("Property", input("Item", "description"));
        const narrative =
          revisions
            .filter((v) => v.kind === "Draft" || v.kind === "Submitted")
            .at(-1)?.body || "";
        const editor =
          '<label>Narrative<textarea required maxlength="4000" name="body">' +
          esc(narrative) +
          "</textarea></label>";
        html +=
          form("Draft", editor, "Save draft") +
          form("Submitted", editor, "Submit for review");
      }
      if (s.role === "supervisor" && latest.kind === "Submitted")
        html +=
          form("Returned", text("Correction requested"), "Return to officer") +
          form("Approved", text("Approval note"), "Approve");
      if (["Approved", "Supplement"].includes(latest.kind)) {
        if (officer && report.officer === s.actor)
          html += form(
            "Supplement",
            text(s.operationalRecords ? "Amendment" : "Supplement"),
            s.operationalRecords ? "Add amendment" : "Supplement",
          );
        if (s.role === "clerk") {
          const residents = (s.recipients || []).filter(
            (entry) => entry.report === report.id,
          );
          const casePhotos = s.photos.filter(
            (entry) => entry.report === report.id,
          );
          const photos = casePhotos
            .map(
              (entry) =>
                '<label><input type="checkbox" name="photos" value="' +
                esc(entry.id) +
                '">Source consulted · ' +
                esc(entry.filename) +
                "</label>",
            )
            .join("");
          const extract =
            '<label>Public extract<textarea required maxlength="4000" name="public_text"></textarea></label>' +
            '<button type="button" data-op="copy-narrative">Copy submitted narrative</button>' +
            '<button type="button" data-op="redact">Redact selected text</button>';
          if (!s.operationalRecords) {
            html += form(
              "Release",
              input("Recipient", "recipient") + photos + extract,
              "Prepare release",
            );
          } else if (residents.length) {
            html += form(
              "Prepare resident release",
              choose(
                "Linked resident intake",
                "intake",
                residents.map((entry) => [
                  entry.intake,
                  entry.label + " · " + entry.intake,
                ]),
              ) +
                photos +
                extract,
              "Prepare release for review",
            );
            for (const draft of (s.releaseDrafts || []).filter(
              (entry) => entry.report === report.id,
            )) {
              const current = draft.case_version === latest.number;
              html +=
                "<h3>Review release to " +
                esc(draft.label) +
                "</h3><p>Approved revision " +
                esc(draft.revision) +
                " · intake " +
                esc(draft.intake) +
                "</p><pre>" +
                esc(draft.public_text) +
                "</pre>";
              const consulted = casePhotos
                .filter((entry) => draft.photos.includes(entry.id))
                .map((entry) => entry.filename);
              if (consulted.length)
                html +=
                  "<p>Sources consulted · " +
                  esc(consulted.join(", ")) +
                  "</p>";
              html += current
                ? form(
                    "Publish resident release",
                    hidden("releaseDraft", draft.id),
                    "Publish reviewed extract",
                  )
                : "<p>The case has changed. Prepare a fresh extract for review.</p>";
            }
          } else {
            html +=
              "<p>Link a resident intake to this case before preparing a release.</p>";
          }
        }
      }
      for (const r of s.releases.filter((x) => x.report === report.id)) {
        html +=
          "<h3>Release to " +
          esc(r.recipient) +
          " · revision " +
          r.revision +
          "</h3><pre>" +
          esc(r.public_text) +
          "</pre>";
        if (s.role === "clerk" && (!s.operationalRecords || r.intake))
          html +=
            '<button data-op="export" data-id="' +
            esc(r.id) +
            '">Save release in Files</button>';
      }
      return html;
    },
    "officer",
  );
}
