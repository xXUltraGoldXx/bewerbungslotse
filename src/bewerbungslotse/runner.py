"""The jobs behind the buttons: search, draft, send, read inbox, self-sending, schedule."""
import contextlib
import datetime as dt
import email.utils
import json
import re
import secrets
import sqlite3
import threading

from . import ai, classify, letters, mailer, scoring, sources, telegram, tracker
from .store import now

try:
    import fcntl
except ImportError:  # Windows: no file lock, the lock below still covers one process
    fcntl = None

_run_lock = threading.Lock()
_track_lock = threading.Lock()
AUTO_MAX_PER_DAY = 10  # hard ceiling for self-sending, whatever the settings say


class Busy(Exception):
    pass


class SentButNotBooked(ValueError):
    pass


def _locked(fn):
    """One run at a time, also across processes (web server next to `bewerbungslotse search` from cron)."""
    def wrapper(store, *a, **kw):
        if not _run_lock.acquire(blocking=False):
            raise Busy("Es läuft schon ein Lauf")
        handle = None
        try:
            if fcntl:
                handle = open(store.dir / "run.lock", "w")
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise Busy("Es läuft schon ein Lauf") from None
            return fn(store, *a, **kw)
        finally:
            if handle:
                handle.close()
            _run_lock.release()
    wrapper.__name__ = fn.__name__
    return wrapper


# ---------------------------------------------------------------- search
@_locked
def run_search(store, fetch=sources.fetch, complete="auto", smtp=None) -> dict:
    found, errors = sources.collect(store, fetch)
    cfg = scoring.config_from(store)
    known = {r["uid"] for r in store.q("SELECT uid FROM jobs")}
    known_pairs = {(scoring.norm_company(r["company"]), r["title"].lower())
                   for r in store.q("SELECT company,title FROM jobs WHERE company!=''")}
    fresh = []
    for job in found:
        job["uid"] = sources.uid(job["url"], job["company"], job["title"])
        pair = (scoring.norm_company(job["company"]), job["title"].lower())
        if job["uid"] in known or not job["title"] or (pair[0] and pair in known_pairs):
            continue
        known.add(job["uid"])
        known_pairs.add(pair)
        job.update(scoring.rule_score(job, cfg))
        job["rule_fit"], job["ai_note"] = job["fit"], ""
        fresh.append(job)

    if complete == "auto":
        complete = ai.completer(store)
    if complete:
        profile = letters.profile_text(store)
        criteria = (f"Must: {', '.join(cfg['must'])}\nNice: {', '.join(cfg['nice'])}\nRemote wish: {cfg['remote']}\n"
                    f"Minimum salary: {cfg['salary_min'] or '-'}\nLocation: {cfg['location'] or '-'}")
        ranked = sorted((j for j in fresh if not j["excluded"]), key=lambda j: -j["points"])
        for job in ranked[:store.num("ai.max_per_run", 20)]:
            result = scoring.ai_score(job, profile, criteria, complete)
            if result:
                job["fit"], job["ai_note"] = result

    for job in fresh:
        job["id"] = _insert_job(store, job, "excluded" if job["excluded"] else "new")
    for e in errors:
        store.log(e, "error")
    good = [j for j in fresh if not j["excluded"]]
    top = sorted((j for j in good if j["fit"] >= 4), key=lambda j: -j["fit"])
    store.log(f"Suche: {len(found)} gefunden, {len(fresh)} neu, {len(good)} passend, {len(top)} mit Fit 4–5, "
              f"{len(errors)} Quellenfehler")
    for job in top[:5]:
        telegram.notify(store, f"Fit {job['fit']}: {job['title']} – {job['company']} ({job['location']})\n{job['url']}",
                        [("Entwurf", f"draft:{job['id']}"), ("Verwerfen", f"skip:{job['id']}")])
    sent = _auto_send(store, smtp or {}, [j["id"] for j in fresh])
    return {"found": len(found), "new": len(fresh), "good": len(good), "top": len(top), "errors": errors, "sent": sent}


def _insert_job(store, job: dict, state: str) -> int:
    return store.x(
        "INSERT INTO jobs(uid,source,company,title,url,location,posted,salary,text,email,remote,fit,rule_fit,points,"
        "reasons,ai_note,excluded,state,found_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (job["uid"], job["source"], job["company"], job["title"], job["url"], job["location"], job["posted"],
         job["salary"], job["text"], job["email"], job["remote"], job["fit"], job["rule_fit"], job["points"],
         json.dumps(job["reasons"], ensure_ascii=False), job["ai_note"], job["excluded"], state, now()))


def add_job(store, form, complete="auto") -> tuple[int, bool]:
    """A job ad pasted by hand (portal, newspaper, a friend). Returns (id, is_new). Nothing is fetched from the
    link, and self-sending never sees these: it only looks at the jobs of its own search run."""
    job = sources._job(source="manuell", **{k: str(form.get(k, "")).strip()
                                              for k in ("title", "company", "url", "location", "salary")})
    # Pasted text is plain already: the HTML stripping for feeds would eat "<...>" the user typed.
    job["text"] = sources._clean(str(form.get("text", "")).replace("\r\n", "\n")).strip()[:20000]
    job["email"] = sources.emails_in(job["text"])
    if not job["title"]:
        raise ValueError("Die Stelle braucht einen Titel.")
    if str(form.get("url", "")).strip() and not job["url"]:
        raise ValueError("Link: nur http(s)-Adressen")
    job["uid"] = sources.uid(job["url"], job["company"], job["title"])
    old = store.one("SELECT id FROM jobs WHERE uid=?", (job["uid"],))
    if old:
        return old["id"], False
    cfg = scoring.config_from(store)
    job.update(scoring.rule_score(job, cfg))
    job["rule_fit"], job["ai_note"] = job["fit"], ""
    if complete == "auto":
        complete = ai.completer(store)
    if complete and not job["excluded"]:
        result = scoring.ai_score(job, letters.profile_text(store), f"Must: {', '.join(cfg['must'])}", complete)
        if result:
            job["fit"], job["ai_note"] = result
    try:
        # The user wants this ad, so it is listed as new; a matching exclusion is still shown on its page.
        return _insert_job(store, job, "new"), True
    except sqlite3.IntegrityError:  # double click
        return store.one("SELECT id FROM jobs WHERE uid=?", (job["uid"],))["id"], False


# ---------------------------------------------------------------- drafts and sending
def create_draft(store, job_id: int, auto: bool = False, complete="auto") -> int:
    job = store.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("Stelle nicht gefunden")
    old = store.one("SELECT id FROM drafts WHERE job_id=? AND state IN ('draft','sending','unclear')", (job_id,))
    if old:
        return old["id"]
    if store.one("SELECT 1 FROM drafts WHERE job_id=? AND state='sent'", (job_id,)):
        raise ValueError("An diese Stelle ging schon eine Bewerbung raus.")
    if complete == "auto":
        complete = ai.completer(store)
    subject, body = letters.draft(store, dict(job), complete)
    try:
        draft_id = store.x("INSERT INTO drafts(job_id,to_addr,subject,body,auto,created) VALUES(?,?,?,?,?,?)",
                           (job_id, job["email"] or "", subject, body, int(auto), now()))
    except sqlite3.IntegrityError:  # a second click created the draft in the meantime
        return store.one("SELECT id FROM drafts WHERE job_id=? AND state IN ('draft','sending','unclear')", (job_id,))["id"]
    store.x("UPDATE jobs SET state='drafted' WHERE id=? AND state='new'", (job_id,))
    return draft_id


def send_draft(store, draft_id: int, **smtp) -> int:
    """Send one draft and book it in the tracker. Returns the application id. Raises ValueError/MailError."""
    # Claimed in the database before anything else: only one caller gets the row, also across processes,
    # and the text that goes out is the text read after the claim. A process that dies while sending leaves
    # 'sending' behind, which settle() turns into 'unclear'. Every later change names this claim, so a send
    # that comes back very late cannot overwrite what the user decided in the meantime.
    claim = f"{now()}#{secrets.token_hex(4)}"
    mine = "id=? AND state='sending' AND sent_at=?"
    if store.change("UPDATE drafts SET state='sending',sent_at=? WHERE id=? AND state='draft'", (claim, draft_id)) != 1:
        raise ValueError("Entwurf nicht gefunden oder schon gesendet")
    try:
        d = store.one("SELECT * FROM drafts WHERE id=?", (draft_id,))
        problems = letters.check(d["to_addr"], d["subject"], d["body"])
        if not store.get("profile.name"):
            problems.append("Im Profil fehlt der Name")
        if problems:
            raise ValueError("; ".join(problems))
        cfg = mailer.smtp_settings(store)
        docs = [(r["name"], store.dir / "documents" / r["stored"])
                for r in store.q("SELECT * FROM documents WHERE attach=1 ORDER BY id")]
        try:
            msg = mailer.build(cfg["sender"], store.get("profile.name"), d["to_addr"], d["subject"], d["body"], docs)
        except OSError:
            raise ValueError("Ein Anhang fehlt auf der Platte. Bitte unter Unterlagen neu hochladen.") from None
    except BaseException:  # nothing has left the machine yet
        store.x(f"UPDATE drafts SET state='draft',sent_at='' WHERE {mine}", (draft_id, claim))
        raise
    try:
        mailer.send(cfg, msg, **smtp)
    except mailer.MailUnclear:
        store.x(f"UPDATE drafts SET state='unclear',sent_at=? WHERE {mine}", (now(), draft_id, claim))
        raise
    except mailer.MailError:
        store.x(f"UPDATE drafts SET state='draft',sent_at='' WHERE {mine}", (draft_id, claim))
        raise
    except BaseException:
        store.x(f"UPDATE drafts SET state='unclear',sent_at=? WHERE {mine}", (now(), draft_id, claim))
        raise
    try:
        # The mail is out, whatever happened to the row since (settle, a reset by the user).
        if store.change("UPDATE drafts SET state='sent',sent_at=? WHERE id=? AND state!='sent'", (now(), draft_id)) != 1:
            # Booked in the meantime (the user confirmed it, or sent it again): no second tracker entry.
            return store.one("SELECT id FROM applications WHERE job_id=? ORDER BY id DESC", (d["job_id"],))["id"]
        return _book(store, d)
    except Exception as e:  # noqa: BLE001 - the mail is out: say so instead of inviting a second send
        with contextlib.suppress(Exception):
            store.log(f"Mail an {d['to_addr']} ist raus, Eintrag gescheitert ({type(e).__name__})", "error")
        raise SentButNotBooked("Die Mail ist verschickt, aber der Eintrag im Tracker ist gescheitert. "
                               "Bitte die Bewerbung von Hand eintragen.") from None


def confirm_sent(store, draft_id: int) -> int:
    """The user found the mail in the sent folder (or got an answer): book the unclear draft as sent."""
    if store.change("UPDATE drafts SET state='sent' WHERE id=? AND state='unclear'", (draft_id,)) != 1:
        raise ValueError("Entwurf nicht gefunden oder schon gesendet")
    try:
        return _book(store, store.one("SELECT * FROM drafts WHERE id=?", (draft_id,)))
    except Exception as e:  # noqa: BLE001
        with contextlib.suppress(Exception):
            store.log(f"Entwurf als verschickt vermerkt, Eintrag gescheitert ({type(e).__name__})", "error")
        raise SentButNotBooked("Als verschickt vermerkt, aber der Eintrag im Tracker ist gescheitert. "
                               "Bitte die Bewerbung von Hand eintragen.") from None


def settle(store, minutes: int = 15) -> None:
    """A send that never reported back (process killed, database error). The wait is generous because the
    SMTP timeout counts per server answer, so a slow but working delivery can take minutes."""
    stale = (dt.datetime.now() - dt.timedelta(minutes=minutes)).isoformat(timespec="seconds")
    store.x("UPDATE drafts SET state='unclear',sent_at=substr(sent_at,1,19) WHERE state='sending' AND sent_at<?", (stale,))


def _book(store, d) -> int:
    job = store.one("SELECT * FROM jobs WHERE id=?", (d["job_id"],)) if d["job_id"] else None
    data = {"company": (job["company"] if job else "")[:200] or d["to_addr"],
            "position": (job["title"] if job else d["subject"])[:200],
            "link": _link(job["url"]) if job else "", "channel": "E-Mail", "applied_on": dt.date.today().isoformat(),
            "status": "applied", "contact_email": d["to_addr"], "salary_wish": store.get("salary.wish")}
    app_id = tracker.save(store, data, job_id=d["job_id"])
    tracker.event(store, app_id, f"Bewerbung per E-Mail gesendet an {d['to_addr']}"
                                 + (" (Selbstversand)" if d["auto"] else ""))
    if job:
        store.x("UPDATE jobs SET state='applied' WHERE id=?", (job["id"],))
    return app_id


def _link(url: str) -> str:
    return url if re.fullmatch(r"https?://[^\s<>\"']{3,497}", url or "") else ""


def track_job(store, job_id: int) -> int:
    """Put a job into the tracker without sending anything (the user applied through a portal)."""
    with _track_lock:  # a double click arrives as two parallel requests
        old = store.one("SELECT id FROM applications WHERE job_id=? ORDER BY id DESC", (job_id,))
        if old:
            app_id = old["id"]
        else:
            job = store.one("SELECT * FROM jobs WHERE id=?", (job_id,))
            # "applied", not "prepared": the inbox only matches replies to applications that went out.
            app_id = tracker.save(store, {"company": job["company"][:200] or classify.NO_COMPANY,
                                          "position": job["title"][:200], "link": _link(job["url"]), "status": "applied",
                                          "applied_on": dt.date.today().isoformat(),
                                          "salary_wish": store.get("salary.wish")}, job_id=job_id)
        store.x("UPDATE jobs SET state='applied' WHERE id=?", (job_id,))
    return app_id


def _auto_send(store, smtp: dict, job_ids: list) -> int:
    """Self-sending, off by default.

    Job ads are untrusted input, so the gates are strict: only jobs found in this run (nothing the user has
    seen, dismissed or drafted by hand), the rule rating alone has to reach the threshold (an AI rating can
    lower the fit but never unlock sending), the ad names exactly one address, that address and that company
    were never written to before, and the letter comes from the template. Within a run every attempt counts
    against the daily cap, successful or not."""
    if not store.flag("auto.enabled") or not job_ids:
        return 0
    today = dt.date.today().isoformat()
    used = store.one("SELECT COUNT(*) n FROM drafts WHERE auto=1 AND state!='draft' AND sent_at LIKE ?",
                     (today + "%",))["n"]
    room = min(store.num("auto.daily_max", 3), AUTO_MAX_PER_DAY) - used
    threshold = max(store.num("auto.threshold", 5), 3)
    jobs = store.q("SELECT * FROM jobs j WHERE state='new' AND excluded='' AND email!='' AND fit>=? AND rule_fit>=? "
                   "AND NOT EXISTS (SELECT 1 FROM drafts d WHERE d.job_id=j.id) ORDER BY fit DESC, points DESC",
                   (threshold, threshold))
    jobs = [j for j in jobs if j["id"] in set(job_ids)]
    known = scoring.config_from(store)["known"]
    written = {_plain_address(r["a"]) for r in store.q(
        "SELECT to_addr a FROM drafts WHERE state!='draft' UNION SELECT contact_email FROM applications") if r["a"]}
    # One mail per company domain, so a single sender cannot collect ten letters with ten made-up company names.
    domains = {classify._domain(a) for a in written} - classify.SHARED_DOMAINS
    sent = attempts = 0
    for job in jobs:
        if attempts >= room:
            break
        company = scoring.norm_company(job["company"])
        addresses = [_plain_address(a) for a in sources.all_emails(job["text"])]
        if not company or company in known or len(addresses) != 1 or addresses[0] in written:
            continue
        domain = classify._domain(addresses[0])
        if domain in domains:
            continue
        attempts += 1
        written.add(addresses[0])
        known.add(company)
        if domain not in classify.SHARED_DOMAINS:
            domains.add(domain)
        try:
            draft_id = create_draft(store, job["id"], auto=True, complete=None)
            send_draft(store, draft_id, **smtp)
        except mailer.MailUnclear as e:
            store.log(f"Selbstversand unklar ({job['company']}): {e}", "error")
            telegram.notify(store, f"Selbstversand unklar: {job['title']} – {job['company']}. Bitte Postausgang prüfen.")
            continue
        except SentButNotBooked as e:
            sent += 1
            store.log(f"Selbstversand ({job['company']}): {e}", "error")
            continue
        except (ValueError, mailer.MailError) as e:
            store.log(f"Selbstversand übersprungen ({job['company']}): {e}", "error")
            store.x("UPDATE drafts SET auto=0 WHERE job_id=? AND state='draft'", (job["id"],))
            continue
        except Exception as e:  # noqa: BLE001 - one job must not end the run
            store.log(f"Selbstversand abgebrochen ({job['company']}): {type(e).__name__}", "error")
            continue
        sent += 1
        store.log(f"Selbstversand: {job['title']} – {job['company']}")
        telegram.notify(store, f"Selbst gesendet (Fit {job['fit']}): {job['title']} – {job['company']}")
    return sent


# ---------------------------------------------------------------- inbox
LABEL = {"interview": "Einladung", "rejection": "Absage", "confirmation": "Eingangsbestätigung",
         "action": "Handlung nötig", "other": "Antwort"}


@_locked
def run_inbox(store, imap_class=None) -> dict:
    kw = {"imap_class": imap_class} if imap_class else {}
    seen = {r["msgid"] for r in store.q("SELECT msgid FROM mails")}
    skipped = []
    mails = mailer.read_inbox(mailer.imap_settings(store), known=seen, skipped=skipped, **kw)
    if skipped:
        store.log(f"Postfach: {len(skipped)} Mails nicht lesbar und übersprungen", "error")
    auto_status = store.flag("inbox.auto_status")
    apps = [a for a in tracker.rows(store) if a["status"] not in ("prepared", "withdrawn")]
    stats = {"read": len(mails), "new": 0, "changed": 0}
    for m in mails:
        if m["msgid"] in seen:
            continue
        seen.add(m["msgid"])
        # A mail from before an application cannot be an answer to it.
        current = [a for a in apps if not _older(m["date"], a["applied_on"])]
        app, sure = classify.match_application(m["from"], m["subject"], m["text"], current)
        if not app:
            continue  # mail without a matching application is private: nothing of it is stored
        kind = classify.classify(m["subject"], m["text"])
        store.x("INSERT INTO mails(msgid,from_addr,subject,date,kind,application_id,snippet,seen_at) VALUES(?,?,?,?,?,?,?,?)",
                (m["msgid"], m["from"], m["subject"], m["date"], kind, app["id"], m["text"][:300], now()))
        stats["new"] += 1
        status = classify.new_status(kind, app["status"]) if sure and auto_status else None
        if status:
            tracker.set_status(store, app["id"], status, f"Mail: {m['subject'][:80]}")
            stats["changed"] += 1
        elif classify.new_status(kind, app["status"]):
            # Not the address the application went to, or status changes are switched off: show it, let the user decide.
            why = "Absender nicht sicher zugeordnet – " if not sure else ""
            tracker.event(store, app["id"], f"Mail ({LABEL[kind]}, {why}Status bitte selbst prüfen): {m['subject'][:120]}")
        else:
            tracker.event(store, app["id"], f"Mail ({LABEL[kind]}): {m['subject'][:120]}")
        if kind in ("interview", "rejection", "action"):
            telegram.notify(store, f"{LABEL[kind]}{'' if sure else ' (Absender prüfen)'}: {app['company']} – "
                                   f"{app['position']}\n{m['subject'][:200]}")
    store.log(f"Postfach: {stats['read']} neu gelesen, {stats['new']} zu Bewerbungen, {stats['changed']} Status geändert")
    return stats


def _plain_address(address: str) -> str:
    # "jobs+7@x" and "jobs@x" reach the same mailbox
    return re.sub(r"\+[^@]*(?=@)", "", address.strip().lower())


def _older(mail_date: str, applied_on: str) -> bool:
    try:
        # one day of slack for time zones
        return email.utils.parsedate_to_datetime(mail_date).date() < dt.date.fromisoformat(applied_on) - dt.timedelta(days=1)
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------- schedule
def telegram_actions(store) -> dict:
    def draft(job_id):
        draft_id = create_draft(store, job_id)
        d = store.one("SELECT * FROM drafts WHERE id=?", (draft_id,))
        telegram.notify(store, f"Entwurf an {d['to_addr'] or '(keine Adresse – in der Oberfläche ergänzen)'}\n"
                               f"Betreff: {d['subject']}\n\n{d['body']}",
                        [("Senden", f"send:{draft_id}")] if d["to_addr"] else None)
        return "Entwurf erstellt."

    def send(draft_id):
        send_draft(store, draft_id)
        return "Gesendet und im Tracker eingetragen."

    def skip(job_id):
        store.x("UPDATE jobs SET state='dismissed' WHERE id=? AND state IN ('new','drafted')", (job_id,))
        return "Verworfen."

    return {"draft": draft, "send": send, "skip": skip}


def due(store, when: dt.datetime | None = None) -> list:
    """Runs that are due now. The daily search runs once the time has passed and it has not run today, so a
    busy minute or a restart does not skip the day."""
    when = when or dt.datetime.now()
    out = []
    at = store.get("schedule.search_time")
    if at and when.strftime("%H:%M") >= at and store.get("state.search_day") != when.date().isoformat():
        out.append("search")
    minutes = store.num("schedule.inbox_minutes")
    if minutes > 0 and store.get("mail.imap_host"):
        last = store.get("state.inbox_at")
        if not last or (when - dt.datetime.fromisoformat(last)).total_seconds() >= minutes * 60:
            out.append("inbox")
    return out


def mark_done(store, name: str, when: dt.datetime | None = None) -> None:
    when = when or dt.datetime.now()
    if name == "search":
        store.set("state.search_day", when.date().isoformat())
    else:
        store.set("state.inbox_at", when.isoformat(timespec="seconds"))


def schedule_forever(store, stop: threading.Event) -> None:
    while not stop.wait(20):
        try:
            settle(store)
            for name in due(store):
                started = dt.datetime.now()  # a run across midnight belongs to the day it started
                try:
                    run_search(store) if name == "search" else run_inbox(store)
                except Busy:
                    continue  # tried again on the next round
                except Exception as e:  # noqa: BLE001 - keep the scheduler alive
                    store.log(f"{name}: {e if isinstance(e, mailer.MailError) else type(e).__name__}", "error")
                mark_done(store, name, started if name == "search" else None)
        except Exception:  # noqa: BLE001
            pass


def start_background(store) -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=schedule_forever, args=(store, stop), daemon=True).start()
    threading.Thread(target=telegram.poll_forever, args=(store, telegram_actions(store), stop), daemon=True).start()
    return stop
