"""Qualify custody, release review and role isolation in a disposable database."""

import os
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from records import records, records_state


def denied(db, action, message):
    try:
        with db.transaction():
            action()
    except ValueError as error:
        assert message in str(error), error
    else:
        raise AssertionError(f"Expected denial: {message}")


def register(db, exercise, actor, role):
    db.execute(
        "INSERT INTO seat(exercise,actor,role,credential_hash) VALUES (%s,%s,%s,%s)",
        (exercise, actor, role, uuid4().hex),
    )
    return {"exercise": exercise, "actor": actor, "role": role, "mode": "operational"}


def act(db, seat, action, **data):
    return records(db, seat, action, data)


def insert_exercise(db, name):
    exercise = db.execute(
        "INSERT INTO exercise(profile,name) VALUES ('Municipal',%s) RETURNING id",
        (name,),
    ).fetchone()["id"]
    db.execute("INSERT INTO agency(exercise, mode) VALUES (%s,'training')", (exercise,))
    return exercise


def insert_call(db, exercise, title):
    return db.execute(
        "INSERT INTO call(exercise,title) VALUES (%s,%s) RETURNING id",
        (exercise, title),
    ).fetchone()["id"]


def insert_intake(db, exercise, call, resident, state="accepted"):
    return db.execute(
        """INSERT INTO intake(exercise,call,display_label,title,location,statement,source,state,mutation,payload_sha256)
        VALUES (%s,%s,%s,'Exercise submission','Library','Training statement','resident',%s,%s,%s) RETURNING id""",
        (exercise, call, resident, state, uuid4(), bytes(32)),
    ).fetchone()["id"]


def assign(db, exercise, actor, call):
    db.execute(
        "INSERT INTO unit(exercise,name,officer) VALUES (%s,%s,%s)",
        (exercise, actor, actor),
    )
    db.execute(
        "INSERT INTO assignment(exercise,call,unit,state) VALUES (%s,%s,%s,'Assigned')",
        (exercise, call, actor),
    )


def main():
    with psycopg.connect(
        os.environ["POLICE_DSN"],
        row_factory=dict_row,
        options="-c search_path=police,pg_catalog",
    ) as db:
        ex = insert_exercise(db, "Records qualification")
        other = insert_exercise(db, "Separate workspace")
        lee = register(db, ex, "Officer Lee", "officer")
        park = register(db, ex, "Officer Park", "officer")
        cruz = register(db, other, "Officer Cruz", "officer")
        lead = register(db, ex, "Supervisor Wells", "supervisor")
        clerk = register(db, ex, "Clerk Vale", "clerk")
        other_clerk = register(db, ex, "Clerk Rivera", "clerk")
        dispatcher = register(db, ex, "Desk A", "dispatcher")
        call = insert_call(db, ex, "Fictional lost key")
        unrelated = insert_call(db, ex, "Unrelated fictional call")
        other_call = insert_call(db, other, "Another workspace")
        denied(
            db,
            lambda: act(db, lee, "Start report", call=unrelated, title="No assignment"),
            "assigned to you",
        )
        assign(db, ex, lee["actor"], call)
        report = act(db, lee, "Start report", call=call, title="Recovered key")["id"]

        def case(seat, action, version=1, **kwargs):
            return act(db, seat, action, report=report, version=version, **kwargs)

        assert case(
            lee, "Register evidence", label="KEY-01", description="Fictional key"
        )
        item = case(
            lee, "Register evidence", label="KEY-01", description="Fictional key"
        )["id"]
        assert not records_state(db, park)["reports"]
        task = dict(followup=str(uuid4()), assignee=park["actor"], instruction="Verify the receipt number")
        denied(db, lambda: case(lee, "Assign follow-up", **task), "Records supervisor")
        case(lead, "Assign follow-up", **task)
        case(lead, "Assign follow-up", **task)
        assert [row["instruction"] for row in records_state(db, park)["followups"]] == [task["instruction"]]
        result = dict(followup=task["followup"], outcome="Receipt verified")
        denied(db, lambda: case(lee, "Complete follow-up", **result), "assigned officer")
        case(park, "Complete follow-up", **result)
        case(park, "Complete follow-up", **result)
        denied(db, lambda: case(park, "Complete follow-up", **{**result,"outcome":"Changed"}), "different result")
        assert not records_state(db, park)["reports"]
        assert records_state(db, lead)["followups"][0]["outcome"] == result["outcome"]
        denied(
            db,
            lambda: case(
                park, "Register evidence", label="KEY-02", description="Another key"
            ),
            "Case access",
        )
        denied(
            db,
            lambda: case(
                clerk, "Register evidence", label="KEY-02", description="Another key"
            ),
            "Officer seat",
        )
        denied(
            db,
            lambda: case(
                park,
                "Transfer evidence",
                evidence=str(item),
                custodyVersion="1",
                custodian=lee["actor"],
                note="Unauthorized",
            ),
            "Case access",
        )
        denied(
            db,
            lambda: case(
                lee,
                "Transfer evidence",
                evidence=str(item),
                custodyVersion="1",
                custodian=cruz["actor"],
                note="Different workspace",
            ),
            "different officer",
        )
        case(
            lee,
            "Transfer evidence",
            evidence=str(item),
            custodyVersion="1",
            custodian=park["actor"],
            note="Sealed transfer",
        )
        assert [row["id"] for row in records_state(db, park)["reports"]] == [report]
        denied(
            db,
            lambda: case(
                park, "Register evidence", label="KEY-02", description="Another key"
            ),
            "originating officer",
        )
        denied(
            db, lambda: case(park, "Draft", body="Unauthorized rewrite"), "unavailable"
        )
        denied(
            db,
            lambda: case(
                lee,
                "Transfer evidence",
                evidence=str(item),
                custodyVersion="2",
                custodian=park["actor"],
                note="Already moved",
            ),
            "current custodian",
        )
        denied(
            db,
            lambda: case(
                park,
                "Transfer evidence",
                evidence=str(item),
                custodyVersion="1",
                custodian=lee["actor"],
                note="Stale",
            ),
            "Custody changed",
        )
        case(
            park,
            "Transfer evidence",
            evidence=str(item),
            custodyVersion="2",
            custodian=lee["actor"],
            note="Sealed return",
        )
        assert not records_state(db, park)["reports"]
        custody = records_state(db, lee)["custody"]
        assert [
            (event["kind"], event["actor"], event["custodian"]) for event in custody
        ] == [
            ("Registered", lee["actor"], lee["actor"]),
            ("Transferred", lee["actor"], park["actor"]),
            ("Transferred", park["actor"], lee["actor"]),
        ]
        assert all(event["at"] for event in custody)
        assert "custody" not in records_state(db, dispatcher)
        assert not records_state(db, cruz)["custody"]

        intake = insert_intake(db, ex, call, "Resident rehearsal")
        other_intake = insert_intake(db, ex, unrelated, "Unrelated resident")
        foreign = insert_intake(db, other, other_call, "Resident in other workspace")
        assert [item["intake"] for item in records_state(db, clerk)["recipients"]] == [
            intake
        ]
        denied(
            db,
            lambda: case(
                clerk,
                "Prepare resident release",
                intake=str(intake),
                public_text="Draft",
            ),
            "approved case",
        )

        case(lee, "Draft", body="Internal note: locker 19")
        case(lee, "Submitted", version=2, body="Internal note: locker 19")
        case(lead, "Returned", version=3, body="Add recovery date")
        case(
            lee,
            "Submitted",
            version=4,
            body="Recovered on the exercise date. Locker 19.",
        )
        case(lead, "Approved", version=5, body="Supervisor approval")
        denied(
            db,
            lambda: case(
                clerk,
                "Release",
                version=6,
                recipient="Arbitrary resident",
                public_text="Public",
            ),
            "clerk seat",
        )
        denied(
            db,
            lambda: case(
                lee,
                "Prepare resident release",
                version=6,
                intake=str(intake),
                public_text="Public",
            ),
            "records clerk",
        )
        for recipient in (other_intake, foreign):
            denied(
                db,
                lambda recipient=recipient: case(
                    clerk,
                    "Prepare resident release",
                    version=6,
                    intake=str(recipient),
                    public_text="Public",
                ),
                "linked to this case",
            )
        stale = case(
            clerk,
            "Prepare resident release",
            version=6,
            intake=str(intake),
            public_text="Original public extract",
        )["id"]
        assert not records_state(db, clerk)["releases"]
        denied(
            db,
            lambda: case(
                other_clerk,
                "Publish resident release",
                version=6,
                releaseDraft=str(stale),
            ),
            "this clerk",
        )
        case(
            lee,
            "Supplement",
            version=6,
            body="Internal amendment. Correction to training date.",
        )
        denied(
            db,
            lambda: case(
                clerk, "Publish resident release", version=7, releaseDraft=str(stale)
            ),
            "changed after preparation",
        )
        draft = case(
            clerk,
            "Prepare resident release",
            version=7,
            intake=str(intake),
            public_text="The recovered key was recorded.",
        )["id"]
        release = case(
            clerk,
            "Publish resident release",
            version=7,
            releaseDraft=str(draft),
            public_text="Forged replacement",
        )["id"]
        assert (
            case(clerk, "Publish resident release", version=7, releaseDraft=str(draft))[
                "id"
            ]
            == release
        )
        issued = records_state(db, clerk)["releases"]
        assert [
            (entry["id"], entry["intake"], entry["revision"], entry["public_text"])
            for entry in issued
        ] == [
            (release, intake, 6, "The recovered key was recorded."),
        ]
        assert "locker" not in issued[0]["public_text"]
        case(lee, "Supplement", version=7, body="Another private amendment.")
        assert records_state(db, clerk)["releases"] == issued
        assert not records_state(db, register(db, other, "Clerk Jay", "clerk"))[
            "releases"
        ]

        named_training = dict(clerk, mode="training")
        assert case(
            named_training,
            "Prepare resident release",
            version=8,
            intake=str(intake),
            public_text="Named training extract",
        )
        training = {key: value for key, value in clerk.items() if key != "mode"}
        assert case(
            training,
            "Release",
            version=8,
            recipient="Historical training recipient",
            public_text="Exercise extract",
        )
        assert not records_state(db, training)["operationalRecords"]
        assert len(records_state(db, training)["releases"]) == 2
        field_call = insert_call(db, ex, "Officer Park field check")
        db.execute(
            """INSERT INTO event(exercise,call,actor,kind,detail)
            VALUES (%s,%s,%s,'Field initiated','Fictional field check')""",
            (ex, field_call, park["actor"]),
        )
        denied(
            db,
            lambda: act(
                db, lee, "Start report", call=field_call, title="Somebody else's call"
            ),
            "assigned to you",
        )
        field_case = act(
            db, park, "Start report", call=field_call, title="Field check"
        )["id"]
        assert [row["id"] for row in records_state(db, park)["reports"]] == [field_case]
        assert [row["id"] for row in records_state(db, lee)["reports"]] == [report]
        db.rollback()
    print(
        "PASS custody transfers, role and workspace isolation, release review, exact approved revision, append-only amendment, and legacy training release."
    )


if __name__ == "__main__":
    main()
