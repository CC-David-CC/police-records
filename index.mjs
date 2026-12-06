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
        ...s.calls.map((c) => [c.id, "Call " + c.id + " · " + c.title]),
      ];
      let html = "<h2>Case records</h2>";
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
          html += form("Supplement", text("Supplement"));
        if (s.role === "clerk")
          html += form(
            "Release",
            input("Recipient", "recipient") +
              s.photos
                .filter((x) => x.report === report.id)
                .map(
                  (x) =>
                    '<label><input type="checkbox" name="photos" value="' +
                    esc(x.id) +
                    '">Source consulted · ' +
                    esc(x.filename) +
                    "</label>",
                )
                .join("") +
              '<label>Public extract · only this text is exported<textarea required maxlength="4000" name="public_text"></textarea></label><button type="button" data-op="copy-narrative">Copy submitted narrative</button><button type="button" data-op="redact">Redact selected text</button>',
            "Prepare release",
          );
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
        if (s.role === "clerk")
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
