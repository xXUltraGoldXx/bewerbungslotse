"""Web interface. One account, everything configurable here."""
import datetime as dt
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse

from flask import (Flask, Response, abort, flash, g, redirect, render_template, request, send_file, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from . import __version__, mailer, runner, sources, tracker
from .i18n import translate
from .store import SECRETS, Store, now

OPEN = {"login", "setup", "static"}  # endpoints reachable without a session
MAX_UPLOAD = 8 * 1024 * 1024

# (key, label, kind, help[, options]) per settings page. kind: text|area|number|select|check|secret|time
SETTINGS = {
    "profil": ("Profil", [
        ("profile.name", "Name", "text", ""),
        ("profile.email", "E-Mail", "text", ""),
        ("profile.phone", "Telefon", "text", ""),
        ("profile.address", "Anschrift", "text", ""),
        ("profile.headline", "Kurzprofil (ein Satz)", "text", "Steht im Anschreiben und oben im Lebenslauf."),
        ("profile.summary", "Über mich (ein Absatz)", "area", ""),
        ("profile.experience", "Berufserfahrung", "area", "Eine Zeile je Station: Zeitraum | Position | Firma | Aufgaben"),
        ("profile.education", "Ausbildung", "area", "Eine Zeile je Abschluss: Zeitraum | Abschluss | Einrichtung"),
        ("profile.skills", "Kenntnisse", "area", "Eine Zeile je Gruppe, z. B. „Sprachen: Python, PHP“"),
        ("profile.languages", "Sprachen", "text", "z. B. Deutsch (Muttersprache), Englisch (fließend)"),
        ("ui.lang", "Sprache der Oberfläche", "select", "", [("de", "Deutsch"), ("en", "English")]),
    ]),
    "suche": ("Suche", [
        ("search.keywords", "Suchbegriffe", "area", "Eine Zeile je Begriff. Damit werden die Quellen abgefragt."),
        ("search.location", "Ort", "text", "Leer = überall."),
        ("search.radius", "Umkreis in km", "number", ""),
        ("search.days", "Höchstalter der Anzeigen in Tagen", "number", ""),
        ("search.remote", "Homeoffice", "select", "", [("any", "egal"), ("some", "teilweise gewünscht"), ("full", "nur remote")]),
        ("search.must", "Pflicht-Stichwörter", "area", "Eine Zeile je Wort. Ohne Treffer höchstens Fit 2."),
        ("search.nice", "Wunsch-Stichwörter", "area", "Geben Pluspunkte."),
        ("search.exclude_title", "Ausschluss im Titel", "area", "z. B. Praktikum, Werkstudent, Junior"),
        ("search.exclude_company", "Ausgeschlossene Firmen", "area", "Eine Zeile je Firma oder Namensteil."),
        ("salary.min", "Gehalts-Untergrenze (€ brutto/Jahr)", "number", "Anzeigen mit niedrigerer Obergrenze fallen raus. Leer = keine Grenze."),
        ("salary.wish", "Gehaltswunsch (€ brutto/Jahr)", "text", ""),
        ("salary.rule", "Gehalt im Anschreiben nennen", "select", "",
         [("never", "nie"), ("on_request", "nur wenn die Anzeige danach fragt"), ("always", "immer")]),
    ]),
    "quellen": ("Quellen", [
        ("sources.ba", "Jobbörse der Bundesagentur für Arbeit", "check", "Öffentliche Schnittstelle, ohne Konto."),
        ("sources.arbeitnow", "Arbeitnow", "check", "Öffentliche Schnittstelle, ohne Konto."),
        ("sources.personio", "Personio-Karriereseiten", "area",
         "Eine Zeile je Firma: der Teil vor .jobs.personio.de, z. B. „beispielfirma“."),
        ("sources.rss", "RSS-/Atom-Feeds", "area", "Eine Adresse je Zeile (https://…)."),
    ]),
    "anschreiben": ("Anschreiben", [
        ("letter.lang", "Sprache", "select", "", [("de", "Deutsch"), ("en", "English")]),
        ("letter.template", "Eigene Vorlage", "area",
         "Leer = Standardvorlage. Platzhalter: {title} {company} {name} {phone} {headline} {summary} {salary}"),
    ]),
    "mail": ("Mailkonto", [
        ("mail.from", "Absenderadresse", "text", ""),
        ("mail.smtp_host", "SMTP-Server", "text", ""),
        ("mail.smtp_port", "SMTP-Port", "number", ""),
        ("mail.smtp_security", "Verschlüsselung", "select", "", [("ssl", "SSL/TLS (465)"), ("starttls", "STARTTLS (587)")]),
        ("mail.smtp_user", "SMTP-Benutzer", "text", ""),
        ("mail.smtp_password", "SMTP-Passwort", "secret", ""),
        ("mail.imap_host", "IMAP-Server", "text", "Leer = Postfach wird nicht gelesen."),
        ("mail.imap_port", "IMAP-Port", "number", ""),
        ("mail.imap_user", "IMAP-Benutzer", "text", "Leer = wie SMTP."),
        ("mail.imap_password", "IMAP-Passwort", "secret", "Leer = wie SMTP."),
        ("mail.imap_folder", "IMAP-Ordner", "text", ""),
    ]),
    "ki": ("KI", [
        ("ai.provider", "Anbieter", "select", "Ohne KI bewerten Regeln, Anschreiben kommen aus der Vorlage.",
         [("none", "keine KI"), ("openai", "OpenAI-kompatibel (auch lokal: Ollama, LM Studio)"), ("anthropic", "Anthropic")]),
        ("ai.base_url", "Adresse (nur OpenAI-kompatibel)", "text",
         "Leer = https://api.openai.com/v1 · Ollama lokal: http://localhost:11434/v1"),
        ("ai.model", "Modell", "text", "Leer = Standard des Anbieters."),
        ("ai.key", "API-Schlüssel", "secret", "Für lokale Modelle meist nicht nötig."),
        ("ai.max_per_run", "Höchstens bewertete Stellen je Lauf", "number", "Begrenzt die Kosten."),
    ]),
    "telegram": ("Telegram", [
        ("telegram.api_url", "API-Adresse", "text", ""),
        ("telegram.token", "Bot-Token", "secret", "Vom BotFather."),
        ("telegram.chat_id", "Chat-ID", "text", "Nur dieser Chat bekommt Nachrichten und darf Knöpfe drücken."),
    ]),
    "automatik": ("Automatik", [
        ("followup.days", "Nachfassen erinnern nach … Tagen", "number",
         "Gilt für Beworben und Eingangsbestätigung ohne Termin. 0 = aus."),
        ("schedule.search_time", "Tägliche Suche um", "time", "Leer = nur von Hand. Ist die Uhrzeit heute schon vorbei, startet die Suche gleich."),
        ("schedule.inbox_minutes", "Postfach lesen alle … Minuten", "number", "0 = nur von Hand."),
        ("inbox.auto_status", "Status aus erkannten Antworten selbst ändern", "check",
         "An = Eingang, Absage und Einladung ändern den Status, wenn die Mail von der angeschriebenen Adresse kommt. Aus = die Mail steht nur im Verlauf. Die Erkennung arbeitet mit Wortmustern und kann danebenliegen."),
        ("auto.enabled", "Selbstversand einschalten", "check",
         "Aus = jede Bewerbung geht erst nach deinem Klick raus. An = passende Stellen mit Mailadresse in der Anzeige werden ohne Rückfrage angeschrieben."),
        ("auto.threshold", "Selbstversand ab Fit", "number", "3 bis 5."),
        ("auto.daily_max", "Höchstens pro Tag", "number", ""),
    ]),
}
EXTRA_PAGES = {"unterlagen": "Unterlagen", "sicherheit": "Sicherheit"}


def _valid(key: str, kind: str, value: str, options) -> str:
    """Normalised value or ValueError."""
    if len(value) > 20000 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
        raise ValueError("ungültige Zeichen oder zu lang")
    if kind == "number":
        if value and not value.isdigit():
            raise ValueError("Zahl erwartet")
    elif kind == "select":
        if value not in [o[0] for o in options]:
            raise ValueError("Auswahl unbekannt")
    elif kind == "time":
        if value and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Uhrzeit als HH:MM")
    elif kind == "check":
        value = "1" if value else "0"
    if kind != "area" and ("\n" in value or "\r" in value):
        raise ValueError("einzeilig erwartet")
    if key in ("ai.base_url", "telegram.api_url") and value:
        scheme = urllib.parse.urlparse(value).scheme
        if scheme not in (("https",) if key == "telegram.api_url" else ("http", "https")):
            raise ValueError("Adresse muss mit https:// beginnen" if key == "telegram.api_url" else "http(s)-Adresse erwartet")
    if key == "sources.rss":
        for line in value.splitlines():
            if line.strip() and urllib.parse.urlparse(line.strip()).scheme not in ("http", "https"):
                raise ValueError("Feeds: nur http(s)-Adressen")
    if key == "auto.threshold" and value and not 3 <= int(value) <= 5:
        raise ValueError("Schwelle zwischen 3 und 5")
    if key == "auto.daily_max" and value and int(value) > runner.AUTO_MAX_PER_DAY:
        raise ValueError(f"höchstens {runner.AUTO_MAX_PER_DAY}")
    if kind == "number" and len(value) > 9:
        raise ValueError("Zahl zu groß")
    return value


def create_app(store: Store | None = None) -> Flask:
    store = store or Store()
    app = Flask(__name__)
    app.secret_key = store.session_key
    app.config.update(SESSION_COOKIE_NAME="bl_session", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      SESSION_COOKIE_SECURE=os.environ.get("BL_HTTPS") == "1",
                      PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=12), MAX_CONTENT_LENGTH=MAX_UPLOAD + 100_000,
                      RUN_SYNC=False)
    app.store = store
    fails: dict = {}  # remote address -> [failed attempts, locked until]
    fails_lock = threading.Lock()
    # Requests for other host names are refused: that closes DNS rebinding against a service on localhost.
    hosts = {"127.0.0.1", "localhost", "[::1]"} | {h.strip().lower() for h in os.environ.get("BL_ALLOWED_HOSTS", "").split(",") if h.strip()}

    def _(text: str) -> str:
        return translate(text, store.get("ui.lang"))

    safe_url = sources.http_url

    app.jinja_env.globals.update(_=_, safe_url=safe_url, STATUS_LABEL=tracker.STATUS_LABEL, version=__version__)
    app.jinja_env.filters["fromjson"] = lambda s: json.loads(s or "[]")

    @app.context_processor
    def _ctx():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return {"csrf": session["csrf"], "lang": store.get("ui.lang"), "logged_in": bool(g.get("user"))}

    @app.before_request
    def _guard():
        host = request.host.lower()
        if "*" not in hosts and host not in hosts and host.rsplit(":", 1)[0] not in hosts:
            abort(400, "Unknown host name. Add it to BL_ALLOWED_HOSTS.")
        if request.endpoint == "static":
            return None
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not sent or not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()):
                flash(_("Sitzung abgelaufen, bitte erneut versuchen."), "error")
                return redirect(request.path if request.endpoint in ("login", "setup") else url_for("dashboard"))
        password = store.get("auth.password")
        if not password:
            return None if request.endpoint == "setup" else redirect(url_for("setup"))
        # The epoch changes with the password, which ends every older session.
        g.user = session.get("auth") == store.get("auth.epoch")
        if not g.user and request.endpoint not in OPEN:
            return redirect(url_for("login"))
        return None

    @app.after_request
    def _headers(resp):
        resp.headers["Content-Security-Policy"] = ("default-src 'none'; style-src 'self'; img-src 'self'; "
                                                   "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if request.endpoint != "static":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def set_password(password: str) -> None:
        store.set("auth.password", generate_password_hash(password))
        store.set("auth.epoch", secrets.token_hex(8))

    def start(fn, *args) -> None:
        def work():
            try:
                fn(store, *args)
            except runner.Busy:
                store.log("Nicht gestartet: es läuft schon ein Lauf.", "error")
            except mailer.MailError as e:
                store.log(str(e), "error")
            except Exception as e:  # noqa: BLE001 - only the type: messages can quote addresses with credentials
                store.log(f"{fn.__name__}: {type(e).__name__}", "error")
        if app.config["RUN_SYNC"]:
            work()
        else:
            threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ auth
    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        if store.get("auth.password"):
            return redirect(url_for("login"))
        if request.method == "POST":
            pw = request.form.get("password", "")
            if len(pw) < 10:
                flash(_("Das Passwort ist zu kurz (mindestens 10 Zeichen)."), "error")
            elif pw != request.form.get("repeat", ""):
                flash(_("Die Passwörter stimmen nicht überein."), "error")
            else:
                set_password(pw)
                session.clear()
                session["auth"] = store.get("auth.epoch")
                session.permanent = True
                return redirect(url_for("dashboard"))
        return render_template("auth.html", mode="setup")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.get("user"):
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            who = request.remote_addr or "?"
            with fails_lock:
                # Counted before the password check, so parallel requests cannot slip past the limit.
                for key in [k for k, v in fails.items() if max(v[1], v[2] + 900) < time.time()]:
                    del fails[key]
                entry = fails.setdefault(who, [0, 0, time.time()])
                locked = entry[1] > time.time()
                if not locked:
                    entry[0] += 1
                    if entry[0] >= 5:
                        entry[1] = time.time() + 300
            if locked:
                flash(_("Zu viele Fehlversuche. Bitte in ein paar Minuten erneut versuchen."), "error")
            elif check_password_hash(store.get("auth.password"), request.form.get("password", "")):
                with fails_lock:
                    fails.pop(who, None)
                session.clear()
                session["auth"] = store.get("auth.epoch")
                session.permanent = True
                return redirect(url_for("dashboard"))
            else:
                flash(_("Falsches Passwort."), "error")
        return render_template("auth.html", mode="login")

    @app.post("/logout")
    def logout():
        if g.get("user"):
            store.set("auth.epoch", secrets.token_hex(8))  # a copied cookie stops working too
        session.clear()
        return redirect(url_for("login"))

    # ------------------------------------------------------------ dashboard
    @app.get("/")
    def dashboard():
        count = lambda sql: store.one(sql)["n"]  # noqa: E731
        stats = {"new": count("SELECT COUNT(*) n FROM jobs WHERE state='new'"),
                 "top": count("SELECT COUNT(*) n FROM jobs WHERE state='new' AND fit>=4"),
                 "drafts": count("SELECT COUNT(*) n FROM drafts WHERE state='draft'"),
                 "apps": count("SELECT COUNT(*) n FROM applications"),
                 "open": count("SELECT COUNT(*) n FROM applications WHERE status IN "
                               "('applied','confirmed','interview','second_interview','offer')")}
        upcoming = store.q("SELECT * FROM applications WHERE appointment>=? ORDER BY appointment LIMIT 5",
                           (dt.datetime.now().strftime("%Y-%m-%dT%H:%M"),))
        todo = {"profile": not store.get("profile.name"), "search": not store.lines("search.keywords"),
                "mail": not store.get("mail.smtp_host")}
        runner.settle(store)
        unclear = store.q("SELECT d.id, d.to_addr, d.subject FROM drafts d WHERE d.state='unclear' ORDER BY d.id")
        return render_template("dashboard.html", stats=stats, upcoming=upcoming, todo=todo, unclear=unclear,
                               due=tracker.due(store, store.num("followup.days", 14)),
                               log=store.q("SELECT * FROM log ORDER BY id DESC LIMIT 6"))

    @app.post("/run/<what>")
    def run(what):
        if what not in ("search", "inbox"):
            abort(404)
        start(runner.run_search if what == "search" else runner.run_inbox)
        flash(_("Lauf gestartet. Das Ergebnis steht gleich im Protokoll."))
        return redirect(request.form.get("back") if request.form.get("back") in ("/jobs", "/inbox") else url_for("dashboard"))

    @app.get("/log")
    def log():
        return render_template("log.html", log=store.q("SELECT * FROM log ORDER BY id DESC LIMIT 200"))

    # ------------------------------------------------------------ jobs
    @app.get("/jobs")
    def jobs():
        state = request.args.get("state", "new")
        fit = request.args.get("fit", "1")
        fit = int(fit) if fit in ("1", "2", "3", "4", "5") else 1
        where, args = "fit>=?", [fit]
        if state in ("new", "drafted", "applied", "dismissed", "excluded"):
            where += " AND state=?"
            args.append(state)
        rows = store.q(f"SELECT * FROM jobs WHERE {where} ORDER BY fit DESC, points DESC, id DESC LIMIT 300", args)
        return render_template("jobs.html", jobs=rows, state=state, fit=fit)

    def job_or_404(job_id):
        return store.one("SELECT * FROM jobs WHERE id=?", (job_id,)) or abort(404)

    @app.route("/jobs/new", methods=["GET", "POST"])
    def job_new():
        if request.method == "POST":
            try:
                job_id, new = runner.add_job(store, request.form)
            except ValueError as e:
                flash(_(str(e)), "error")
                return render_template("job_new.html", f=request.form)
            flash(_("Stelle aufgenommen und bewertet." if new else "Diese Stelle ist schon in der Liste."))
            return redirect(url_for("job", job_id=job_id))
        return render_template("job_new.html", f={})

    @app.get("/jobs/<int:job_id>")
    def job(job_id):
        row = job_or_404(job_id)
        draft = store.one("SELECT id FROM drafts WHERE job_id=? ORDER BY id DESC", (job_id,))
        return render_template("job.html", job=row, draft=draft)

    @app.post("/jobs/<int:job_id>/<action>")
    def job_action(job_id, action):
        row = job_or_404(job_id)
        if action == "dismiss":
            store.x("UPDATE jobs SET state='dismissed' WHERE id=?", (job_id,))
            return redirect(url_for("jobs"))
        if action == "restore":
            store.x("UPDATE jobs SET state='new' WHERE id=?", (job_id,))
            return redirect(url_for("job", job_id=job_id))
        if action == "draft":
            try:
                return redirect(url_for("draft", draft_id=runner.create_draft(store, job_id)))
            except ValueError as e:
                flash(str(e), "error")
                return redirect(url_for("job", job_id=job_id))
        if action == "track":
            app_id = runner.track_job(store, job_id)
            flash(_("In den Tracker eingetragen."))
            return redirect(url_for("application", app_id=app_id))
        abort(404)

    # ------------------------------------------------------------ drafts
    def draft_or_404(draft_id):
        return store.one("SELECT * FROM drafts WHERE id=?", (draft_id,)) or abort(404)

    @app.get("/drafts/<int:draft_id>")
    def draft(draft_id):
        runner.settle(store)
        d = draft_or_404(draft_id)
        return render_template("draft.html", d=d, job=store.one("SELECT * FROM jobs WHERE id=?", (d["job_id"],)),
                               docs=store.q("SELECT * FROM documents WHERE attach=1 ORDER BY id"))

    @app.post("/drafts/<int:draft_id>")
    def draft_save(draft_id):
        d = draft_or_404(draft_id)
        if d["state"] == "draft":
            f = request.form
            store.x("UPDATE drafts SET to_addr=?,subject=?,body=? WHERE id=? AND state='draft'",
                    (f.get("to_addr", "").strip()[:200], f.get("subject", "").strip()[:200], f.get("body", "")[:20000], draft_id))
            flash(_("Entwurf gespeichert."))
        return redirect(url_for("draft", draft_id=draft_id))

    @app.post("/drafts/<int:draft_id>/send")
    def draft_send(draft_id):
        draft_or_404(draft_id)
        try:
            app_id = runner.send_draft(store, draft_id)
        except (ValueError, mailer.MailError) as e:
            flash(str(e), "error")
            return redirect(url_for("draft", draft_id=draft_id))
        flash(_("Gesendet und im Tracker eingetragen."))
        return redirect(url_for("application", app_id=app_id))

    @app.post("/drafts/<int:draft_id>/reset")
    def draft_reset(draft_id):
        draft_or_404(draft_id)
        store.x("UPDATE drafts SET state='draft',sent_at='',auto=0 WHERE id=? AND state='unclear'", (draft_id,))
        return redirect(url_for("draft", draft_id=draft_id))

    @app.post("/drafts/<int:draft_id>/confirm")
    def draft_confirm(draft_id):
        draft_or_404(draft_id)
        try:
            app_id = runner.confirm_sent(store, draft_id)
        except ValueError as e:
            flash(str(e), "error")
            return redirect(url_for("draft", draft_id=draft_id))
        flash(_("In den Tracker eingetragen."))
        return redirect(url_for("application", app_id=app_id))

    @app.post("/drafts/<int:draft_id>/delete")
    def draft_delete(draft_id):
        d = draft_or_404(draft_id)
        if d["state"] == "draft":
            store.x("DELETE FROM drafts WHERE id=? AND state='draft'", (draft_id,))
            store.x("UPDATE jobs SET state='new' WHERE id=? AND state='drafted'", (d["job_id"],))
            flash(_("Entwurf gelöscht."))
        return redirect(url_for("jobs"))

    # ------------------------------------------------------------ tracker
    @app.get("/tracker")
    def tracker_list():
        status, search = request.args.get("status", ""), request.args.get("q", "")[:100]
        status = status if status in tracker.STATUSES else ""
        return render_template("tracker.html", apps=tracker.rows(store, status, search), status=status, q=search,
                               statuses=tracker.STATUSES, stats=tracker.stats(store))

    @app.post("/tracker/import")
    def import_csv():
        file = request.files.get("file")
        data = file.read(MAX_UPLOAD + 1) if file else b""
        if not data or len(data) > MAX_UPLOAD:
            flash(_("Bitte eine CSV-Datei bis 8 MB wählen."), "error")
            return redirect(url_for("tracker_list"))
        added, skipped, problems = tracker.from_csv(store, data, lambda s: translate(s, "en"))
        flash(f"{_('Importiert')}: {added} · {_('schon vorhanden')}: {skipped}")
        for problem in problems[:5]:
            flash(problem, "error")
        if len(problems) > 5:
            flash(f"{_('Weitere Fehler')}: {len(problems) - 5}", "error")
        return redirect(url_for("tracker_list"))

    @app.post("/tracker/<int:app_id>/followup")
    def followup(app_id):
        store.one("SELECT id FROM applications WHERE id=?", (app_id,)) or abort(404)
        tracker.event(store, app_id, tracker.FOLLOWED_UP)
        flash(_("Als nachgefasst vermerkt."))
        return redirect(url_for("dashboard"))

    @app.route("/tracker/new", methods=["GET", "POST"])
    def application_new():
        if request.method == "POST":
            try:
                app_id = tracker.save(store, tracker.clean(request.form))
            except ValueError as e:
                flash(_(str(e)), "error")
                return render_template("application.html", a=request.form, events=[], new=True)
            flash(_("Gespeichert."))
            return redirect(url_for("application", app_id=app_id))
        return render_template("application.html", a={"status": "prepared"}, events=[], new=True)

    @app.route("/tracker/<int:app_id>", methods=["GET", "POST"])
    def application(app_id):
        a = store.one("SELECT * FROM applications WHERE id=?", (app_id,)) or abort(404)
        if request.method == "POST":
            try:
                tracker.save(store, tracker.clean(request.form), app_id)
            except ValueError as e:
                flash(_(str(e)), "error")
            else:
                flash(_("Gespeichert."))
            return redirect(url_for("application", app_id=app_id))
        events = store.q("SELECT * FROM events WHERE application_id=? ORDER BY id DESC", (app_id,))
        return render_template("application.html", a=a, events=events, new=False)

    @app.post("/tracker/<int:app_id>/delete")
    def application_delete(app_id):
        a = store.one("SELECT job_id FROM applications WHERE id=?", (app_id,))
        store.x("DELETE FROM applications WHERE id=?", (app_id,))
        if a:  # undoes a mistaken "applied myself"; a job that was written to stays applied
            store.x("UPDATE jobs SET state=CASE WHEN EXISTS (SELECT 1 FROM drafts WHERE job_id=jobs.id) THEN 'drafted' "
                    "ELSE 'new' END WHERE id=? AND state='applied' "
                    "AND NOT EXISTS (SELECT 1 FROM applications WHERE job_id=jobs.id) "
                    "AND NOT EXISTS (SELECT 1 FROM drafts WHERE job_id=jobs.id AND state!='draft')", (a["job_id"],))
        flash(_("Bewerbung gelöscht."))
        return redirect(url_for("tracker_list"))

    def download(data, mime: str, name: str) -> Response:
        return Response(data, mimetype=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/tracker/export.csv")
    def export_csv():
        return download(tracker.to_csv(store, _), "text/csv; charset=utf-8", "bewerbungen.csv")

    @app.get("/tracker/export.xlsx")
    def export_xlsx():
        return download(tracker.to_xlsx(store, _),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "bewerbungen.xlsx")

    @app.get("/tracker/calendar.ics")
    def export_ics():
        return download(tracker.to_ics(tracker.rows(store)), "text/calendar; charset=utf-8", "termine.ics")

    @app.get("/tracker/<int:app_id>/termin.ics")
    def export_ics_one(app_id):
        a = store.one("SELECT * FROM applications WHERE id=?", (app_id,)) or abort(404)
        return download(tracker.to_ics([a]), "text/calendar; charset=utf-8", f"termin-{app_id}.ics")

    # ------------------------------------------------------------ inbox
    @app.get("/inbox")
    def inbox():
        mails = store.q("SELECT m.*, a.company, a.position FROM mails m LEFT JOIN applications a ON a.id=m.application_id "
                        "ORDER BY m.id DESC LIMIT 200")
        return render_template("inbox.html", mails=mails)

    # ------------------------------------------------------------ cv
    @app.get("/cv")
    def cv():
        split = lambda key: [[p.strip() for p in line.split("|")] for line in store.lines(key)]  # noqa: E731
        profile = {k: store.get(f"profile.{k}") for k in ("name", "email", "phone", "address", "headline", "summary", "languages")}
        return render_template("cv.html", p=profile, experience=split("profile.experience"),
                               education=split("profile.education"), skills=store.lines("profile.skills"))

    # ------------------------------------------------------------ settings
    @app.get("/settings")
    def settings_home():
        return redirect(url_for("settings", page="profil"))

    @app.route("/settings/<page>", methods=["GET", "POST"])
    def settings(page):
        pages = {**{k: v[0] for k, v in SETTINGS.items()}, **EXTRA_PAGES}
        if page not in pages:
            abort(404)
        fields = SETTINGS.get(page, ("", []))[1]
        if request.method == "POST" and fields:
            try:
                clean = {}
                for key, label, kind, _help, *rest in fields:
                    if kind == "secret":
                        if request.form.get(f"clear:{key}"):
                            clean[key] = ""
                        elif request.form.get(key, "").strip():
                            clean[key] = request.form[key].strip()
                            if key == "telegram.token" and not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", clean[key]):
                                raise ValueError("Bot-Token hat nicht die Form 123456:ABC…")
                        continue
                    try:
                        clean[key] = _valid(key, kind, request.form.get(key, "").strip(), rest[0] if rest else None)
                    except ValueError as e:
                        raise ValueError(f"{label}: {e}") from None
            except ValueError as e:
                flash(str(e), "error")
            else:
                for key, value in clean.items():
                    store.set(key, value)
                flash(_("Gespeichert."))
            return redirect(url_for("settings", page=page))
        values = {key: ("" if key in SECRETS else store.get(key)) for key, *_rest in fields}
        isset = {key: store.has(key) for key in SECRETS}
        return render_template("settings.html", page=page, pages=pages, fields=fields, values=values, isset=isset,
                               docs=store.q("SELECT * FROM documents ORDER BY id"))

    @app.post("/settings/mail/test")
    def mail_test():
        try:
            mailer.test_smtp(mailer.smtp_settings(store))
            flash(_("SMTP-Verbindung steht."))
            if store.get("mail.imap_host"):
                mailer.read_inbox(mailer.imap_settings(store), days=1, limit=1)
                flash(_("IMAP-Verbindung steht."))
        except mailer.MailError as e:
            flash(str(e), "error")
        return redirect(url_for("settings", page="mail"))

    @app.post("/settings/sicherheit/password")
    def password_change():
        new = request.form.get("new", "")
        if not check_password_hash(store.get("auth.password"), request.form.get("current", "")):
            flash(_("Falsches Passwort."), "error")
        elif len(new) < 10:
            flash(_("Das Passwort ist zu kurz (mindestens 10 Zeichen)."), "error")
        elif new != request.form.get("repeat", ""):
            flash(_("Die Passwörter stimmen nicht überein."), "error")
        else:
            set_password(new)
            session.clear()
            flash(_("Passwort geändert. Bitte neu anmelden."))
            return redirect(url_for("login"))
        return redirect(url_for("settings", page="sicherheit"))

    # ------------------------------------------------------------ documents
    @app.post("/documents")
    def document_upload():
        file = request.files.get("file")
        data = file.read(MAX_UPLOAD + 1) if file else b""
        if not data.startswith(b"%PDF-") or len(data) > MAX_UPLOAD:
            flash(_("Nur PDF-Dateien bis 8 MB."), "error")
            return redirect(url_for("settings", page="unterlagen"))
        shown = re.sub(r"[^\w .()+-]", "_", (request.form.get("name") or file.filename or "Dokument").strip())[:80] or "Dokument"
        if not shown.lower().endswith(".pdf"):
            shown += ".pdf"
        stored = secrets.token_hex(16) + ".pdf"
        path = store.dir / "documents" / stored
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        store.x("INSERT INTO documents(name,stored,size) VALUES(?,?,?)", (shown, stored, len(data)))
        flash(_("Hochgeladen."))
        return redirect(url_for("settings", page="unterlagen"))

    def doc_or_404(doc_id):
        return store.one("SELECT * FROM documents WHERE id=?", (doc_id,)) or abort(404)

    @app.get("/documents/<int:doc_id>")
    def document(doc_id):
        d = doc_or_404(doc_id)
        if not (store.dir / "documents" / d["stored"]).is_file():
            abort(404)
        return send_file(store.dir / "documents" / d["stored"], mimetype="application/pdf", as_attachment=True,
                         download_name=d["name"])

    @app.post("/documents/<int:doc_id>/<action>")
    def document_action(doc_id, action):
        d = doc_or_404(doc_id)
        if action == "toggle":
            store.x("UPDATE documents SET attach=1-attach WHERE id=?", (doc_id,))
        elif action == "delete":
            store.x("DELETE FROM documents WHERE id=?", (doc_id,))
            (store.dir / "documents" / d["stored"]).unlink(missing_ok=True)
        else:
            abort(404)
        return redirect(url_for("settings", page="unterlagen"))

    @app.errorhandler(OverflowError)
    def _too_big(_e):
        return "Not found", 404

    return app


def set_password_cli(store: Store, password: str) -> None:
    store.set("auth.password", generate_password_hash(password))
    store.set("auth.epoch", secrets.token_hex(8))
    store.log(f"Passwort per Kommandozeile gesetzt ({now()})")
