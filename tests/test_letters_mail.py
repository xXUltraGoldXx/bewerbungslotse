import email

import pytest

from bewerbungslotse import letters, mailer

GOOD = " ".join(["Wort"] * 60)


def test_template_draft_and_salary_rule(store):
    store.set("profile.name", "Kim Beispiel")
    store.set("salary.wish", "68.000")
    job = {"title": "Python Entwickler", "company": "Nordlicht", "text": "Bitte nennen Sie Ihre Gehaltsvorstellung."}
    subject, body = letters.draft(store, job)
    assert subject == "Bewerbung als Python Entwickler" and "68.000" in body and "{" not in body
    _, body = letters.draft(store, {**job, "text": "kein Wort dazu"})
    assert "68.000" not in body
    store.set("salary.rule", "always")
    assert "68.000" in letters.draft(store, {**job, "text": ""})[1]
    store.set("salary.rule", "never")
    assert "68.000" not in letters.draft(store, job)[1]


def test_ai_draft_falls_back_to_template(store):
    job = {"title": "T", "company": "C", "text": ""}
    subject, body = letters.draft(store, job, lambda s, u: "Subject: Hallo\n\n" + GOOD)
    assert subject == "Hallo" and body == GOOD
    assert letters.draft(store, job, lambda s, u: "kaputt")[0] == "Bewerbung als T"

    def boom(s, u):
        raise RuntimeError
    assert letters.draft(store, job, boom)[0] == "Bewerbung als T"


def test_broken_custom_template_does_not_crash(store):
    for template in ("Hallo {title} {unbekannt} {", "Hallo {title.x}", "Hallo {title[0]} {0}"):
        store.set("letter.template", template)
        assert letters.draft(store, {"title": "T", "company": "C", "text": ""})[1]


@pytest.mark.parametrize("to,subject,body,ok", [
    ("jobs@firma.example", "Bewerbung", GOOD, True),
    ("", "Bewerbung", GOOD, False),
    ("a@b.example, c@d.example", "Bewerbung", GOOD, False),
    ("jobs@firma.example", "Bewerbung\nBcc: x@y.example", GOOD, False),
    ("jobs@firma.example", "Bewerbung", "zu kurz", False),
    ("jobs@firma.example", "Bewerbung", GOOD + " {company}", False),
    ("jobs@firma.example", "Bewerbung", GOOD + " [Name der Firma]", False),
    ("jobs@firma.example", "Bewerbung", GOOD + " Ihre Anzeige Dev [Company X] passt", True),
])
def test_check(to, subject, body, ok):
    assert (letters.check(to, subject, body) == []) is ok


def test_build_rejects_header_injection(tmp_path):
    pdf = tmp_path / "cv.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    msg = mailer.build("me@example.org", "Kim", "jobs@firma.example", "Bewerbung", "Text", [("CV.pdf", pdf)])
    assert msg["To"] == "jobs@firma.example" and len(list(msg.iter_attachments())) == 1
    with pytest.raises(ValueError):
        mailer.build("me@example.org", "Kim", "jobs@firma.example", "A\nBcc: evil@example.org", "Text", [])


class FakeSMTP:
    sent, log = [], []

    def __init__(self, host, port, timeout=None, context=None):
        FakeSMTP.log.append(("connect", host, port, context is not None))

    def starttls(self, context=None):
        FakeSMTP.log.append(("starttls",))

    def login(self, user, password):
        FakeSMTP.log.append(("login", user, password))

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)

    def quit(self):
        pass


def test_send_uses_tls_and_login():
    FakeSMTP.sent, FakeSMTP.log = [], []
    cfg = {"host": "smtp.example.org", "port": 587, "security": "starttls", "user": "u", "password": "p", "sender": "me@example.org"}
    mailer.send(cfg, mailer.build("me@example.org", "", "a@b.example", "S", "T", []), smtp_ssl=FakeSMTP, smtp_plain=FakeSMTP)
    assert FakeSMTP.log == [("connect", "smtp.example.org", 587, False), ("starttls",), ("login", "u", "p")]
    assert len(FakeSMTP.sent) == 1
    with pytest.raises(mailer.MailError):
        mailer.send({**cfg, "host": ""}, FakeSMTP.sent[0], smtp_ssl=FakeSMTP, smtp_plain=FakeSMTP)


def make_imap(messages):
    class FakeIMAP:
        calls = []
        search_answer = "OK"

        def __init__(self, host, port, ssl_context=None, timeout=None):
            FakeIMAP.calls.append(("timeout", timeout))

        def login(self, user, password):
            pass

        def select(self, folder, readonly=False):
            FakeIMAP.calls.append(("select", folder, readonly))
            return "OK", [b"1"]

        def search(self, charset, *criteria):
            return FakeIMAP.search_answer, [b" ".join(str(i + 1).encode() for i in range(len(messages)))]

        def fetch(self, num, what):
            FakeIMAP.calls.append(("fetch", what))
            if messages[int(num) - 1] == b"NO":
                return "NO", [b"refused"]
            return "OK", [(b"1 (BODY[] {1}", messages[int(num) - 1]), b")"]

        def logout(self):
            pass
    return FakeIMAP


def raw_mail(sender, subject, body, msgid, html=False):
    m = email.message.EmailMessage()
    m["From"], m["Subject"], m["Message-ID"], m["Date"] = sender, subject, msgid, "Mon, 05 Jan 2026 10:00:00 +0100"
    m.set_content(body, subtype="html" if html else "plain")
    return m.as_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")  # as a mail server delivers it


def test_read_inbox_is_read_only_and_decodes():
    imap = make_imap([raw_mail("Jörg Müller <j@firma.example>", "Einladung zum Gespräch", "<p>Hallo <b>Kim</b></p>", "<1@x>", html=True)])
    cfg = {"host": "imap.example.org", "port": 993, "user": "u", "password": "p", "folder": "INBOX"}
    mails = mailer.read_inbox(cfg, imap_class=imap)
    assert mails[0]["from"].startswith("Jörg Müller") and mails[0]["text"] == "Hallo Kim"
    assert ("select", '"INBOX"', True) in imap.calls and ("fetch", "(BODY.PEEK[])") in imap.calls
    assert ("timeout", 30) in imap.calls
    # known mails are not downloaded again
    imap.calls.clear()
    assert mailer.read_inbox(cfg, imap_class=imap, known={"<1@x>"}) == []
    assert ("fetch", "(BODY.PEEK[])") not in imap.calls


def test_refused_commands_are_reported_not_swallowed():
    cfg = {"host": "imap.example.org", "port": 993, "user": "u", "password": "p", "folder": "INBOX"}
    good = raw_mail("a@b.example", "S", "T", "<1@x>")
    skipped = []
    assert len(mailer.read_inbox(cfg, imap_class=make_imap([b"NO", good]), skipped=skipped)) == 1 and len(skipped) == 1
    imap = make_imap([good])
    imap.search_answer = "NO"
    with pytest.raises(mailer.MailError):
        mailer.read_inbox(cfg, imap_class=imap)
    # two mails without Message-ID and the same head are two mails
    def bare(text):
        return f"From: a@b.example\r\nSubject: S\r\nDate: Mon, 05 Jan 2026 10:00:00 +0100\r\n\r\n{text}".encode()
    ids = {m["msgid"] for m in mailer.read_inbox(cfg, imap_class=make_imap([bare("eins"), bare("zwei")]))}
    assert len(ids) == 2


def test_sender_name_with_comma_stays_one_address():
    msg = mailer.build("me@example.org", "Beispiel, Kim", "a@b.example", "S", "T", [])
    assert msg["From"].addresses[0].addr_spec == "me@example.org" and len(msg["From"].addresses) == 1


def test_quit_error_after_accepted_mail_is_success():
    class DropsOnQuit(FakeSMTP):
        def quit(self):
            raise OSError("connection reset")
    FakeSMTP.sent = []
    cfg = {"host": "h", "port": 465, "security": "ssl", "user": "", "password": "", "sender": "me@example.org"}
    mailer.send(cfg, mailer.build("me@example.org", "", "a@b.example", "S", "T", []), smtp_ssl=DropsOnQuit, smtp_plain=DropsOnQuit)
    assert len(FakeSMTP.sent) == 1


def test_errors_never_quote_the_password():
    class OddLogin(FakeSMTP):
        def login(self, user, password):
            password.encode("ascii")
    cfg = {"host": "h", "port": 465, "security": "ssl", "user": "u", "password": "geheimä123", "sender": "me@example.org"}
    for call in (lambda: mailer.test_smtp(cfg, smtp_ssl=OddLogin, smtp_plain=OddLogin),
                 lambda: mailer.send(cfg, mailer.build("me@example.org", "", "a@b.example", "S", "T", []), smtp_ssl=OddLogin, smtp_plain=OddLogin)):
        with pytest.raises(mailer.MailError) as e:
            call()
        assert "geheim" not in str(e.value) and "ä" not in str(e.value) and not isinstance(e.value, mailer.MailUnclear)
