import io
import re
from pathlib import Path

import openpyxl

from bewerbungslotse import demo, i18n, web
from conftest import token

PW = "correct horse battery"


def test_first_visit_goes_to_setup_then_login_is_required(app):
    c = app.test_client()
    assert c.get("/").headers["Location"].endswith("/setup")
    t = token(c, "/setup")
    assert "zu kurz" in c.post("/setup", data={"csrf": t, "password": "short", "repeat": "short"}).get_data(as_text=True)
    c.post("/setup", data={"csrf": t, "password": PW, "repeat": PW})
    assert c.get("/").status_code == 200
    # setup is closed afterwards and a fresh browser has to sign in
    other = app.test_client()
    assert other.get("/setup").headers["Location"].endswith("/login")
    for path in ("/", "/jobs", "/tracker", "/tracker/export.csv", "/settings/mail", "/documents/1", "/cv", "/log"):
        assert other.get(path).headers["Location"].endswith("/login"), path


def test_login_rate_limit_and_wrong_password(app, client):
    c = app.test_client()
    t = token(c)
    for _ in range(5):
        assert "Falsches Passwort" in c.post("/login", data={"csrf": t, "password": "nope"}).get_data(as_text=True)
    locked = c.post("/login", data={"csrf": t, "password": PW})
    assert "Zu viele Fehlversuche" in locked.get_data(as_text=True)
    assert c.get("/").status_code == 302


def test_post_without_csrf_token_changes_nothing(client, store):
    r = client.raw_post("/tracker/new", data={"company": "X", "position": "Y", "status": "applied"})
    assert r.status_code == 302 and not store.q("SELECT 1 FROM applications")
    r = client.raw_post("/tracker/new", data={"csrf": "wrong", "company": "X", "position": "Y", "status": "applied"})
    assert not store.q("SELECT 1 FROM applications")
    client.raw_post("/logout", data={})
    assert client.get("/").status_code == 200  # still signed in
    for token_value in ("ü", "²", "x" * 5000):
        assert client.raw_post("/tracker/new", data={"csrf": token_value, "company": "X"}).status_code == 302
    r = client.raw_post("/tracker/new", data={}, headers={"Referer": "https://evil.example//evil.example/p"})
    assert r.headers["Location"] == "/"
    assert client.raw_post("/tracker/new", data={}, headers={"Referer": "http://[x"}).status_code == 302


def test_unknown_host_names_are_refused(app, client, monkeypatch):
    assert client.get("/", headers={"Host": "rebind.evil.example"}).status_code == 400
    assert client.get("/", headers={"Host": "127.0.0.1:8484"}).status_code != 400
    assert client.get("/", headers={"Host": "[::1]:8484"}).status_code != 400
    monkeypatch.setenv("BL_ALLOWED_HOSTS", "lotse.example.org")
    from bewerbungslotse.web import create_app
    other = create_app(app.store).test_client()
    assert other.get("/login", headers={"Host": "lotse.example.org"}).status_code == 200


def test_logout_ends_copied_sessions(app, client):
    cookie = client.get_cookie("bl_session").value
    client.post("/logout")
    thief = app.test_client()
    thief.set_cookie("bl_session", cookie)
    assert thief.get("/tracker").status_code == 302


def test_odd_parameters_do_not_crash(client):
    for path in ("/jobs?fit=²", "/jobs?fit=99999999999999999999", "/jobs/99999999999999999999999",
                 "/tracker/99999999999999999999999", "/documents/99999999999999999999999"):
        assert client.get(path).status_code in (200, 404), path


def test_security_headers_and_cookie(client, app):
    r = client.get("/")
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["Cache-Control"] == "no-store"
    assert app.config["SESSION_COOKIE_HTTPONLY"] and app.config["SESSION_COOKIE_SAMESITE"] == "Strict"
    assert "<script" not in r.get_data(as_text=True)


def test_password_change_ends_other_sessions(app, client):
    r = client.post("/settings/sicherheit/password", data={"current": PW, "new": "another long password", "repeat": "another long password"})
    assert r.headers["Location"].endswith("/login")
    assert client.get("/").status_code == 302


def test_tracker_crud_export_and_ics(client, store):
    r = client.post("/tracker/new", data={"company": "=cmd|' /C calc'!A0", "position": "Dev <b>", "status": "interview",
                                          "applied_on": "2026-01-05", "appointment": "2026-01-12T10:30",
                                          "link": "https://firma.example/job", "notes": "Zeile1\nZeile2"})
    app_id = int(r.headers["Location"].rsplit("/", 1)[1])
    page = client.get(f"/tracker/{app_id}").get_data(as_text=True)
    assert "Dev &lt;b&gt;" in page and "Dev <b>" not in page
    csv = client.get("/tracker/export.csv").get_data(as_text=True)
    assert "'=cmd" in csv and "Einladung" in csv  # formula defused
    book = openpyxl.load_workbook(io.BytesIO(client.get("/tracker/export.xlsx").data))
    assert book.active["A2"].value.startswith("'=") and book.active["C2"].value == "Einladung"
    ics = client.get(f"/tracker/{app_id}/termin.ics").get_data(as_text=True)
    assert "DTSTART:20260112T103000" in ics and "BEGIN:VEVENT" in ics and "\r\n" in ics
    assert client.get("/tracker/calendar.ics").status_code == 200
    bad = client.post(f"/tracker/{app_id}", data={"company": "X", "position": "Y", "status": "applied", "link": "javascript:alert(1)"},
                      follow_redirects=True).get_data(as_text=True)
    assert "http(s)" in bad
    client.post(f"/tracker/{app_id}", data={"company": "X", "position": "Y", "status": "rejected"})
    assert any("Einladung → Absage" in e["text"] for e in store.q("SELECT text FROM events"))
    client.post(f"/tracker/{app_id}/delete")
    assert not store.q("SELECT 1 FROM applications") and not store.q("SELECT 1 FROM events")


def test_settings_secrets_never_come_back(client, store):
    client.post("/settings/mail", data={"mail.smtp_host": "smtp.example.org", "mail.smtp_port": "587", "mail.smtp_security": "starttls",
                                        "mail.smtp_password": "hunter2-geheim", "mail.imap_port": "993"})
    assert store.get("mail.smtp_password") == "hunter2-geheim" and store.get("mail.smtp_port") == "587"
    page = client.get("/settings/mail").get_data(as_text=True)
    assert "hunter2" not in page and "ist gesetzt" in page
    # empty field keeps the value, the checkbox removes it
    client.post("/settings/mail", data={"mail.smtp_port": "587", "mail.smtp_security": "ssl", "mail.imap_port": "993"})
    assert store.get("mail.smtp_password") == "hunter2-geheim"
    client.post("/settings/mail", data={"mail.smtp_port": "587", "mail.smtp_security": "ssl", "mail.imap_port": "993",
                                        "clear:mail.smtp_password": "1"})
    assert store.get("mail.smtp_password") == ""


def test_settings_validation(client, store):
    def save(page, **data):
        return client.post(f"/settings/{page}", data=data, follow_redirects=True).get_data(as_text=True)
    assert "Zahl erwartet" in save("mail", **{"mail.smtp_port": "abc", "mail.smtp_security": "ssl"})
    assert "Auswahl unbekannt" in save("mail", **{"mail.smtp_port": "1", "mail.smtp_security": "none"})
    assert "https://" in save("telegram", **{"telegram.api_url": "http://x.example"})
    assert "nur http(s)" in save("quellen", **{"sources.rss": "file:///etc/passwd"})
    assert "Schwelle" in save("automatik", **{"auto.threshold": "1", "schedule.inbox_minutes": "0", "auto.daily_max": "3"})
    assert "höchstens 10" in save("automatik", **{"auto.threshold": "4", "schedule.inbox_minutes": "0", "auto.daily_max": "500"})
    assert "Bot-Token" in save("telegram", **{"telegram.api_url": "https://api.telegram.org", "telegram.token": "kein token"})
    save("telegram", **{"telegram.api_url": "https://api.telegram.org", "telegram.token": " 123456:ABC-def_1 "})
    assert store.get("telegram.token") == "123456:ABC-def_1"
    assert store.get("auto.threshold") == "5" and store.get("sources.rss") == ""
    assert client.get("/settings/gibtsnicht").status_code == 404


def test_documents_upload_only_pdf(client, store):
    def upload(data, name="cv.pdf"):
        return client.post("/documents", data={"file": (io.BytesIO(data), name), "name": "../../etc/Lebens lauf"},
                           content_type="multipart/form-data", follow_redirects=True).get_data(as_text=True)
    assert "Nur PDF" in upload(b"<html>not a pdf</html>")
    assert "Hochgeladen" in upload(b"%PDF-1.4 content")
    doc = store.one("SELECT * FROM documents")
    assert "/" not in doc["name"] and doc["name"].endswith(".pdf") and re.fullmatch(r"[0-9a-f]{32}\.pdf", doc["stored"])
    assert client.get(f"/documents/{doc['id']}").data == b"%PDF-1.4 content"
    client.post(f"/documents/{doc['id']}/toggle")
    assert store.one("SELECT attach FROM documents")["attach"] == 0
    client.post(f"/documents/{doc['id']}/delete")
    assert not list((store.dir / "documents").iterdir())


def test_demo_pages_render_in_both_languages(client, store):
    assert demo.fill(store) and not demo.fill(store)
    assert store.get("profile.name") == "Kim Beispiel"
    job_id = store.one("SELECT id FROM jobs WHERE state='new'")["id"]
    app_id = store.one("SELECT id FROM applications")["id"]
    draft_id = store.one("SELECT id FROM drafts")["id"]
    pages = ["/", "/jobs", "/jobs?state=all&fit=3", f"/jobs/{job_id}", f"/drafts/{draft_id}", "/tracker", f"/tracker/{app_id}",
             "/tracker/new", "/inbox", "/cv", "/log"] + [f"/settings/{p}" for p in list(web.SETTINGS) + list(web.EXTRA_PAGES)]
    for lang in ("de", "en"):
        store.set("ui.lang", lang)
        for path in pages:
            r = client.get(path)
            assert r.status_code == 200, path
    assert "Applications" in client.get("/").get_data(as_text=True)


def test_demo_never_overwrites_a_real_profile(store):
    store.set("profile.name", "Echt")
    assert not demo.fill(store) and store.get("profile.name") == "Echt"


def test_unclear_draft_can_be_reset(client, store):
    demo.fill(store)
    draft_id = store.one("SELECT id FROM drafts")["id"]
    store.x("UPDATE drafts SET state='unclear' WHERE id=?", (draft_id,))
    assert "ist offen" in client.get(f"/drafts/{draft_id}").get_data(as_text=True)
    client.post(f"/drafts/{draft_id}/reset")
    assert store.one("SELECT state FROM drafts")["state"] == "draft"


def test_missing_file_broken_link_and_odd_dates(client, store):
    demo.fill(store)
    store.x("INSERT INTO documents(name,stored,size) VALUES('weg.pdf','gibtesnicht.pdf',1)")
    doc_id = store.one("SELECT id FROM documents WHERE stored='gibtesnicht.pdf'")["id"]
    assert client.get(f"/documents/{doc_id}").status_code == 404
    job_id = store.one("SELECT id FROM jobs")["id"]
    store.x("UPDATE jobs SET url='https://[x' WHERE id=?", (job_id,))
    assert client.get(f"/jobs/{job_id}").status_code == 200
    app_id = store.one("SELECT id FROM applications")["id"]
    store.x("UPDATE applications SET link='https://[x', appointment='0999-01-01T10:00' WHERE id=?", (app_id,))
    assert client.get(f"/tracker/{app_id}").status_code == 200
    assert client.get("/tracker/calendar.ics").status_code == 200
    r = client.post("/tracker/new", data={"company": "X", "position": "Y", "status": "applied", "appointment": "9999-12-31T23:30"})
    assert not store.q("SELECT 1 FROM applications WHERE company='X' AND appointment!=''")


def test_job_actions(client, store):
    demo.fill(store)
    job_id = store.one("SELECT id FROM jobs WHERE state='new' AND email!=''")["id"]
    r = client.post(f"/jobs/{job_id}/draft")
    draft_path = r.headers["Location"]
    client.post(draft_path, data={"to_addr": "x@y.example", "subject": "Neu", "body": "Text"})
    assert store.one("SELECT subject FROM drafts WHERE job_id=?", (job_id,))["subject"] == "Neu"
    # sending without SMTP settings fails with a message and keeps the draft
    page = client.post(draft_path + "/send", follow_redirects=True).get_data(as_text=True)
    assert "flash error" in page and store.one("SELECT state FROM drafts WHERE job_id=?", (job_id,))["state"] == "draft"
    client.post(draft_path + "/delete")
    assert store.one("SELECT state FROM jobs WHERE id=?", (job_id,))["state"] == "new"
    client.post(f"/jobs/{job_id}/dismiss")
    assert store.one("SELECT state FROM jobs WHERE id=?", (job_id,))["state"] == "dismissed"
    r = client.post(f"/jobs/{job_id}/track")
    assert "/tracker/" in r.headers["Location"]
    assert client.post(f"/jobs/{job_id}/explode").status_code == 404


def test_every_interface_text_has_an_english_translation():
    root = Path(web.__file__).parent
    texts = set()
    for template in (root / "templates").glob("*.html"):
        texts |= set(re.findall(r"_\('((?:[^'\\]|\\.)*)'\)", template.read_text()))
    for title, fields in web.SETTINGS.values():
        texts.add(title)
        for field in fields:
            texts |= {field[1], field[3]} | {label for _, label in (field[4] if len(field) > 4 else [])}
    texts |= set(web.EXTRA_PAGES.values()) | set(web.tracker.STATUS_LABEL.values()) | set(web.tracker.EXPORT_HEAD)
    texts |= {"Einladung", "Absage", "Eingangsbestätigung", "Handlung nötig", "Antwort", "Neu", "Entwurf", "Beworben", "Verworfen", "Aussortiert", "Alle"}
    same_in_both = {"", "Fit", "Status", "Link", "Text", "Tracker", "Telegram", "Name", "Deutsch", "English", "Arbeitnow",
                    "Export CSV", "Export Excel", "Anthropic"}
    missing = sorted(t for t in texts - same_in_both if t not in i18n.EN)
    assert not missing, missing


def test_deleting_the_entry_brings_a_self_applied_job_back(client, store):
    job = store.x("INSERT INTO jobs(uid,company,title,url,text,email,state) VALUES('u','Nordlicht GmbH','Python Dev','','','','new')")
    state = lambda: store.one("SELECT state FROM jobs")["state"]  # noqa: E731

    def track_and_delete():
        client.post(f"/jobs/{job}/track")
        assert state() == "applied"
        entry = store.one("SELECT id FROM applications")["id"]
        for _ in range(2):  # double click
            assert client.post(f"/tracker/{entry}/delete").status_code == 302

    track_and_delete()
    assert state() == "new"
    draft = store.x("INSERT INTO drafts(job_id) VALUES(?)", (job,))
    track_and_delete()
    assert state() == "drafted"
    store.x("UPDATE drafts SET state='sent' WHERE id=?", (draft,))
    track_and_delete()
    assert state() == "applied"
