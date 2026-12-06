from dispatch import field, require


def records(db, seat, action, data):
    ex, actor, role = seat["exercise"], seat["actor"], seat["role"]
    if action == "Start report":
        require(role == "officer", "Officer seat required.")
        call = data.get("call") or None
        if call:
            existing = db.execute(
                "SELECT id FROM report WHERE exercise=%s AND call=%s", (ex, call)
            ).fetchone()
            if existing:
                return existing
        row = db.execute(
            "INSERT INTO report(exercise,call,title,officer) VALUES (%s,%s,%s,%s) RETURNING id",
            (ex, call, field(data, "title", 120), actor),
        ).fetchone()
        db.execute(
            "INSERT INTO revision(exercise,report,number,actor,kind,body) VALUES (%s,%s,1,%s,'Draft','')",
            (ex, row["id"], actor),
        )
        return row
    report = data.get("report")
    base = (ex, report)
    previous = db.execute(
        "SELECT v.*,r.officer FROM revision v JOIN report r ON (v.exercise,v.report)=(r.exercise,r.id) WHERE v.exercise=%s AND v.report=%s ORDER BY number DESC LIMIT 1",
        base,
    ).fetchone()
    require(
        previous and previous["number"] == data.get("version"),
        "Refresh to use the current revision.",
    )
    kind = previous["kind"]
    owner = previous["officer"] == actor and role == "officer"
    editable = owner and kind in ("Returned", "Draft")
    if action in ("Party", "Property"):
        require(editable, "Only the officer editing the draft may add details.")
        if action == "Party":
            db.execute(
                "INSERT INTO party VALUES (%s,%s,%s,%s)",
                base + (field(data, "name"), field(data, "partyRole")),
            )
        else:
            db.execute(
                "INSERT INTO property VALUES (%s,%s,%s)",
                base + (field(data, "description"),),
            )
        return
    if action == "Release":
        require(
            role == "clerk" and kind in ("Approved", "Supplement"),
            "An approved case and clerk seat are required.",
        )
        # An explicit public extract. Internal narratives and attachments are excluded.
        release = db.execute(
            "INSERT INTO release(exercise,report,revision,actor,recipient,public_text) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            base
            + (
                previous["number"],
                actor,
                field(data, "recipient"),
                field(data, "public_text"),
            ),
        ).fetchone()
        photos = data.get("photos", [])
        require(
            isinstance(photos, list) and len(photos) <= 100,
            "Choose source photos for this case.",
        )
        for photo in photos:
            result = db.execute(
                """INSERT INTO release_photo
                SELECT r.exercise,r.id,%s,p.id FROM report r JOIN call c ON (c.exercise,c.id)=(r.exercise,r.call)
                JOIN source s ON (s.exercise,s.id)=(c.exercise,c.source)
                JOIN webos_helpdesk.incident_photo p ON p.incident=s.incident
                WHERE r.exercise=%s AND r.id=%s AND p.id=%s""",
                (release["id"], ex, report, photo),
            )
            require(result.rowcount == 1, "Photo belongs to a different incident.")
        return release
    allowed = {
        "Draft": editable,
        "Submitted": editable,
        "Returned": role == "supervisor" and kind == "Submitted",
        "Approved": role == "supervisor" and kind == "Submitted",
        "Supplement": owner and kind in ("Approved", "Supplement"),
    }
    require(
        allowed.get(action), "This action is unavailable for this seat or report state."
    )
    db.execute(
        "INSERT INTO revision(exercise,report,number,actor,kind,body) VALUES (%s,%s,%s,%s,%s,%s)",
        base + (previous["number"] + 1, actor, action, field(data, "body")),
    )
