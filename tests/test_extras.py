"""Pasted job ads, follow-up reminders, statistics and CSV import."""
import datetime as dt
import io

from bewerbungslotse import runner, tracker


def app_row(store, company="Nordlicht", position="Dev", status="applied", days=30, **kw):
    applied = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    return tracker.save(store, tracker.clean({"company": company, "position": position, "status": status,
                                              "applied_on": applied, **kw}))


def test_pasted_ad_is_rated_and_kept_as_typed(client, store):
    store.set("search.must", "Python")
    data = {"title": "Python Dev", "company": "Nordlicht", "url": "https://jobs.example.org/1",
            "text": "Wir suchen <b> Python & mehr.\r\nBewerbung an jobs@nordlicht.example"}
    assert client.post("/jobs/new", data).status_code == 302
    client.post("/jobs/new", data)  # double click
    job, = store.q("SELECT * FROM jobs")
    assert job["source"] == "manuell" and job["state"] == "new" and job["points"] == 3
    assert job["email"] == "jobs@nordlicht.example"
    assert "<b> Python & mehr.\n" in job["text"]
    assert "&lt;b&gt;" in client.get(f"/jobs/{job['id']}").get_data(as_text=True)


def test_pasted_ad_needs_title_and_http_link(client, store):
    for data in ({"title": ""}, {"title": "Dev", "url": "javascript:alert(1)"}):
        assert client.post("/jobs/new", data).status_code == 200
    assert not store.q("SELECT 1 FROM jobs")


def test_pasted_ad_is_never_self_sent(client, store):
    store.set("auto.enabled", "1")
    store.set("auto.threshold", "3")
    store.set("search.must", "Python")
    client.post("/jobs/new", {"title": "Python Dev", "text": "jobs@nordlicht.example"})
    result = runner.run_search(store, fetch=lambda *a, **kw: "{}", complete=None)
    assert result["sent"] == 0 and not store.q("SELECT 1 FROM drafts")


def test_follow_up_list(client, store):
    old = app_row(store)
    app_row(store, company="Fresh", days=2)
    app_row(store, company="Invited", status="interview")
    assert [r["id"] for r in tracker.due(store, 14)] == [old]
    assert tracker.due(store, 0) == []
    assert "Nachfassen" in client.get("/").get_data(as_text=True)
    client.post(f"/tracker/{old}/followup")
    assert tracker.due(store, 14) == []
    assert client.post("/tracker/999/followup").status_code == 404


def test_statistics_remember_an_invitation_followed_by_a_rejection(store):
    a = app_row(store, company="A")
    tracker.set_status(store, a, "interview", "Mail")
    tracker.set_status(store, a, "rejected", "Mail")
    app_row(store, company="B")
    app_row(store, company="C", status="rejected")
    app_row(store, company="D", status="prepared")
    assert tracker.stats(store) == {"sent": 3, "answered": 67, "interviews": 33}


def test_tracker_filter(client, store):
    app_row(store, company="Österreich AG")
    app_row(store, company="Zeta", status="rejected")
    assert [r["company"] for r in tracker.rows(store, search="österreich")] == ["Österreich AG"]
    assert [r["company"] for r in tracker.rows(store, status="rejected")] == ["Zeta"]
    page = client.get("/tracker?q=zeta&status=bogus").get_data(as_text=True)
    assert "Zeta" in page and "Österreich AG" not in page


def upload(client, data: bytes):
    return client.post("/tracker/import", {"file": (io.BytesIO(data), "x.csv")},
                       content_type="multipart/form-data", follow_redirects=True).get_data(as_text=True)


def test_export_can_be_imported_again_in_both_languages(client, store):
    app_row(store, company="=Formel GmbH", notes="Zeile 1\nZeile 2; mit Semikolon")
    for label in (lambda s: s, lambda s: __import__("bewerbungslotse.i18n").i18n.translate(s, "en")):
        data = tracker.to_csv(store, label).encode()
        store.x("DELETE FROM applications")
        assert "Importiert: 1" in upload(client, data)
        row, = tracker.rows(store)
        assert row["company"] == "=Formel GmbH" and row["status"] == "applied" and "Semikolon" in row["notes"]
        assert "schon vorhanden: 1" in upload(client, data)


def test_import_from_a_hand_made_sheet(client, store):
    page = upload(client, "Stelle,Firma,Beworben am\nDev,Müller,3.5.2026\n,Ohne Stelle,\n".encode("cp1252"))
    assert "Importiert: 1" in page and "Zeile 3" in page
    row, = tracker.rows(store)
    assert (row["company"], row["applied_on"], row["status"]) == ("Müller", "2026-05-03", "applied")
    assert "Kopfzeile" in upload(client, b"a,b\n1,2\n")
    assert "Kopfzeile" in upload(client, b"\x00\x01binary")
