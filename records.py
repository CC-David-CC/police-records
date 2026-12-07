from dispatch import field, require

RECORD_ACTIONS = {
    "Start report",
    "Draft",
    "Submitted",
    "Returned",
    "Approved",
    "Supplement",
    "Party",
    "Property",
    "Release",
    "Register evidence",
    "Transfer evidence",
    "Prepare resident release",
    "Publish resident release",
    "Assign follow-up",
    "Complete follow-up",
}

RECORD_ROLES = {"officer", "supervisor", "clerk", "instructor"}
NAMED_MODES = {"operational", "training"}


def records_state(db, seat):
    ex, role = seat["exercise"], seat["role"]

    def rows(query):
        return db.execute(query, (ex,)).fetchall()

    if role not in RECORD_ROLES:
        return {
            "reports": rows(
                "SELECT id,call FROM report WHERE exercise=%s AND call IS NOT NULL ORDER BY id"
            )
        }

    named = seat.get("mode") in NAMED_MODES
    accessible = None
    if named and role == "officer":
        accessible = [
            row["report"]
            for row in db.execute(
                "SELECT report FROM officer_case_access WHERE exercise=%s AND actor=%s",
                (ex, seat["actor"]),
            ).fetchall()
        ]

    def scoped(query, report_column="report"):
        condition = (
            f" AND {report_column}=ANY(%s::int[])" if accessible is not None else ""
        )
        params = (ex, accessible) if accessible is not None else (ex,)
        return db.execute(query.format(scope=condition), params).fetchall()

    result = {
        key: scoped(
            f"SELECT * FROM {table} WHERE exercise=%s{{scope}} ORDER BY {order}",
            "id" if table == "report" else "report",
        )
        for key, table, order in [
            ("reports", "report", "id"),
            ("versions", "revision", "report,number"),
            ("parties", "party", "name"),
            ("items", "property", "description"),
            ("releasePhotos", "release_photo", "report,release,photo"),
            ("evidence", "evidence_item", "report,label,id"),
            ("custody", "custody_event", "report,evidence,number"),
        ]
    }
    result["photos"] = scoped(
        "SELECT report,id,filename,original FROM case_photo WHERE exercise=%s{scope} ORDER BY id"
    )
    result["releases"] = scoped(
        """SELECT r.*,d.intake FROM release r
        LEFT JOIN release_recipient link ON (link.exercise,link.report,link.release)=(r.exercise,r.report,r.id)
        LEFT JOIN release_draft d ON (d.exercise,d.report,d.id)=(link.exercise,link.report,link.draft)
        WHERE r.exercise=%s{scope} ORDER BY r.at,r.id""",
        "r.report",
    )
    result["operationalRecords"] = named
    if named:
        result["incidentPlaces"] = scoped("""SELECT r.id AS report,p.label,p.latitude,p.longitude,p.revision
            FROM report r JOIN portal.incident_place p ON (r.exercise,r.call)=(p.exercise,p.call)
            WHERE r.exercise=%s{scope} ORDER BY r.id,p.intake""","r.id")
    if named and db.execute("SELECT to_regclass('vehicle_registry.case_lookup_event') IS NOT NULL AS installed").fetchone()["installed"]:
        visible_reports = [row["id"] for row in result["reports"]]
        db.execute("""INSERT INTO case_vehicle_lookup(exercise,report,event_id,lookup)
            SELECT r.exercise,r.id,e.event_id,e.lookup FROM report r
            JOIN vehicle_registry.case_lookup_event e ON (e.agency,e.incident)=(r.exercise,r.call)
            WHERE r.exercise=%s AND r.id=ANY(%s::int[]) ON CONFLICT(event_id) DO NOTHING""",
            (ex,visible_reports))
        result["vehicleLookups"] = scoped("""SELECT c.report,e.plate,e.incident_at,e.consulted_at,
            e.vin,e.holder_label,e.revision,e.event_id,c.received_at,
            ARRAY(SELECT v.reason FROM vehicle_registry.plate_revision v
              WHERE (v.agency,v.assignment)=(e.agency,e.assignment) AND v.revision>e.revision
              ORDER BY v.revision) AS changes
            FROM case_vehicle_lookup c JOIN vehicle_registry.case_lookup_event e
            ON (e.agency,e.event_id)=(c.exercise,c.event_id)
            WHERE c.exercise=%s{scope} ORDER BY e.consulted_at""","c.report")
    if named:
        result["followups"] = scoped(
            """SELECT f.*,r.outcome,r.completed_at FROM case_followup f
            LEFT JOIN case_followup_result r USING(exercise,report,id)
            WHERE f.exercise=%s{scope} ORDER BY f.assigned_at,f.id""", "f.report",
        )
    result["officers"] = rows(
        "SELECT actor FROM seat WHERE exercise=%s AND role='officer' ORDER BY actor"
    )
    if role == "clerk" and result["operationalRecords"]:
        result["recipients"] = rows(
            "SELECT report,intake,label FROM case_resident WHERE exercise=%s ORDER BY report,label,intake"
        )
        result["releaseDrafts"] = db.execute(
            """SELECT d.id,d.report,d.revision,d.case_version,d.intake,d.public_text,d.actor,d.at,
              i.label,ARRAY(SELECT photo FROM release_draft_photo p
                WHERE (p.exercise,p.report,p.draft)=(d.exercise,d.report,d.id) ORDER BY photo) AS photos
            FROM release_draft d
            JOIN case_resident i ON (i.exercise,i.report,i.intake)=(d.exercise,d.report,d.intake)
            LEFT JOIN release_recipient r ON (r.exercise,r.report,r.draft)=(d.exercise,d.report,d.id)
            WHERE d.exercise=%s AND d.actor=%s
              AND r.release IS NULL ORDER BY d.at,d.id""",
            (ex, seat["actor"]),
        ).fetchall()
    return result


def evidence_command(db, base, actor, role, owner, action, data):
    require(role == "officer", "Officer seat required.")
    if action == "Register evidence":
        require(owner, "Only the originating officer may register evidence.")
        label, description = field(data, "label", 120), field(data, "description")
        item = db.execute(
            """INSERT INTO evidence_item(exercise,report,label,description)
            VALUES (%s,%s,%s,%s) ON CONFLICT(exercise,report,label) DO NOTHING RETURNING id""",
            base + (label, description),
        ).fetchone()
        if not item:
            stored = db.execute(
                "SELECT id,description FROM evidence_item WHERE exercise=%s AND report=%s AND label=%s",
                base + (label,),
            ).fetchone()
            require(
                stored and stored["description"] == description,
                "Use a distinct evidence label.",
            )
            return {"id": stored["id"]}
        db.execute(
            """INSERT INTO custody_event(exercise,report,evidence,number,actor,custodian,kind,note)
            VALUES (%s,%s,%s,1,%s,%s,'Registered','')""",
            base + (item["id"], actor, actor),
        )
        return item

    evidence = field(data, "evidence", 36)
    recipient = field(data, "custodian")
    previous = db.execute(
        """SELECT number,custodian FROM custody_event WHERE exercise=%s AND report=%s AND evidence=%s
        ORDER BY number DESC LIMIT 1""",
        base + (evidence,),
    ).fetchone()
    require(
        previous and previous["custodian"] == actor,
        "Only the current custodian may transfer this evidence.",
    )
    require(
        str(previous["number"]) == str(data.get("custodyVersion")),
        "Custody changed. Refresh and review the current holder.",
    )
    require(
        recipient != actor
        and db.execute(
            "SELECT 1 FROM seat WHERE exercise=%s AND actor=%s AND role='officer'",
            (base[0], recipient),
        ).fetchone(),
        "Choose a different officer in this workspace.",
    )
    db.execute(
        """INSERT INTO custody_event(exercise,report,evidence,number,actor,custodian,kind,note)
        VALUES (%s,%s,%s,%s,%s,%s,'Transferred',%s)""",
        base
        + (evidence, previous["number"] + 1, actor, recipient, field(data, "note")),
    )


def photo_choices(data):
    photos = data.get("photos", [])
    require(
        isinstance(photos, list)
        and len(photos) <= 100
        and all(isinstance(photo, str) for photo in photos)
        and len(set(photos)) == len(photos),
        "Choose distinct source photos for this case.",
    )
    return photos


def resident_release(db, base, actor, action, case_version, data):
    if action == "Prepare resident release":
        intake = field(data, "intake", 36)
        linked = db.execute(
            "SELECT intake FROM case_resident WHERE exercise=%s AND report=%s AND intake=%s",
            base + (intake,),
        ).fetchone()
        require(linked, "Choose a resident linked to this case.")
        approved = db.execute(
            "SELECT number FROM revision WHERE exercise=%s AND report=%s AND kind='Approved' ORDER BY number DESC LIMIT 1",
            base,
        ).fetchone()
        require(approved, "Approve the case before drafting a release.")
        draft = db.execute(
            """INSERT INTO release_draft(exercise,report,revision,case_version,intake,actor,public_text)
            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            base
            + (
                approved["number"],
                case_version,
                intake,
                actor,
                field(data, "public_text"),
            ),
        ).fetchone()
        for photo in photo_choices(data):
            result = db.execute(
                """INSERT INTO release_draft_photo
                SELECT exercise,report,%s,id FROM case_photo WHERE exercise=%s AND report=%s AND id=%s""",
                (draft["id"], *base, photo),
            )
            require(result.rowcount == 1, "Photo belongs to a different incident.")
        return draft

    draft_id = field(data, "releaseDraft", 36)
    draft = db.execute(
        """SELECT d.*,i.label,r.release FROM release_draft d
        JOIN case_resident i ON (i.exercise,i.report,i.intake)=(d.exercise,d.report,d.intake)
        LEFT JOIN release_recipient r ON (r.exercise,r.report,r.draft)=(d.exercise,d.report,d.id)
        WHERE d.exercise=%s AND d.report=%s AND d.id=%s AND d.actor=%s""",
        base + (draft_id, actor),
    ).fetchone()
    require(draft, "Review a release draft prepared by this clerk for this case.")
    if draft["release"]:
        return {"id": draft["release"]}
    require(
        draft["case_version"] == case_version,
        "The case changed after preparation. Review a new draft.",
    )
    release = db.execute(
        """INSERT INTO release(exercise,report,revision,actor,recipient,public_text)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
        base + (draft["revision"], actor, draft["label"], draft["public_text"]),
    ).fetchone()
    db.execute(
        "INSERT INTO release_recipient VALUES (%s,%s,%s,%s)",
        base + (release["id"], draft["id"]),
    )
    db.execute(
        """INSERT INTO release_photo
        SELECT exercise,report,%s,photo FROM release_draft_photo
        WHERE exercise=%s AND report=%s AND draft=%s""",
        (release["id"], *base, draft["id"]),
    )
    return release


def records(db, seat, action, data):
    ex, actor, role = seat["exercise"], seat["actor"], seat["role"]
    named = seat.get("mode") in NAMED_MODES
    if action == "Start report":
        require(role == "officer", "Officer seat required.")
        call = data.get("call") or None
        if call:
            if named:
                require(
                    db.execute(
                        """SELECT id FROM call c WHERE c.exercise=%s AND c.id=%s AND (
                     EXISTS(SELECT 1 FROM assignment a JOIN unit u ON (a.exercise,a.unit)=(u.exercise,u.name)
                      WHERE (a.exercise,a.call)=(c.exercise,c.id) AND u.officer=%s)
                     OR EXISTS(SELECT 1 FROM event e WHERE (e.exercise,e.call)=(c.exercise,c.id)
                      AND e.actor=%s AND e.kind='Field initiated')
                    )""",
                        (ex, call, actor, actor),
                    ).fetchone(),
                    "Choose a call assigned to you or initiated by your desk.",
                )
            existing = db.execute(
                "SELECT id,officer FROM report WHERE exercise=%s AND call=%s",
                (ex, call),
            ).fetchone()
            if existing:
                require(
                    not named or existing["officer"] == actor,
                    "Another officer owns the linked case.",
                )
                return {"id": existing["id"]}
        row = db.execute(
            "INSERT INTO report(exercise,call,title,officer) VALUES (%s,%s,%s,%s) RETURNING id",
            (ex, call, field(data, "title", 120), actor),
        ).fetchone()
        db.execute(
            "INSERT INTO revision(exercise,report,number,actor,kind,body) VALUES (%s,%s,1,%s,'Draft','')",
            (ex, row["id"], actor),
        )
        return row
    require(role in RECORD_ROLES, "A Records desk is required.")
    report = data.get("report")
    base = (ex, report)
    if action == "Complete follow-up":
        require(named and role == "officer", "A named officer desk is required.")
        task = base + (field(data, "followup", 36),)
        outcome = field(data, "outcome")
        require(db.execute(
            """SELECT 1 FROM case_followup WHERE exercise=%s AND report=%s
            AND id=%s AND assigned_to=%s""", task + (actor,),
        ).fetchone(), "Only the assigned officer may complete this follow-up.")
        db.execute(
            """INSERT INTO case_followup_result(exercise,report,id,outcome)
            VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""", task + (outcome,),
        )
        require(db.execute(
            "SELECT outcome FROM case_followup_result WHERE exercise=%s AND report=%s AND id=%s",
            task,
        ).fetchone()["outcome"] == outcome, "This follow-up already has a different result.")
        return
    if named and role == "officer":
        require(
            db.execute(
                "SELECT 1 FROM officer_case_access WHERE exercise=%s AND report=%s AND actor=%s",
                base + (actor,),
            ).fetchone(),
            "Case access is limited to the originating officer, current custodians and officers with open follow-ups.",
        )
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
    if action == "Assign follow-up":
        require(named and role == "supervisor", "A Records supervisor must assign case follow-up.")
        recipient, instruction = field(data, "assignee"), field(data, "instruction")
        require(db.execute("SELECT 1 FROM seat WHERE exercise=%s AND actor=%s AND role='officer'",
                           (ex, recipient)).fetchone(), "Choose an officer in this agency.")
        task = base + (field(data, "followup", 36),)
        db.execute("""INSERT INTO case_followup(exercise,report,id,assigned_by,assigned_to,instruction)
                   VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""", task + (actor,recipient,instruction))
        require(db.execute("""SELECT 1 FROM case_followup WHERE exercise=%s AND report=%s AND id=%s
                           AND assigned_by=%s AND assigned_to=%s AND instruction=%s""",
                           task + (actor,recipient,instruction)).fetchone(), "This follow-up already exists with different details.")
        return
    if action in ("Register evidence", "Transfer evidence"):
        return evidence_command(db, base, actor, role, owner, action, data)
    if action in ("Prepare resident release", "Publish resident release"):
        require(
            named and role == "clerk" and kind in ("Approved", "Supplement"),
            "An approved case and a named records clerk are required.",
        )
        return resident_release(db, base, actor, action, previous["number"], data)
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
            not named and role == "clerk" and kind in ("Approved", "Supplement"),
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
        for photo in photo_choices(data):
            result = db.execute(
                """INSERT INTO release_photo
                SELECT exercise,report,%s,id FROM case_photo WHERE exercise=%s AND report=%s AND id=%s""",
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
