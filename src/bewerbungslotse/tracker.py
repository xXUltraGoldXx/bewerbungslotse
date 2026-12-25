"""Application tracker: validation, history, CSV/XLSX export and ICS appointments."""
import csv
import datetime as dt
import zlib
import io
import re

from .store import now

STATUSES = ("prepared", "applied", "confirmed", "interview", "second_interview", "offer", "rejected", "withdrawn")
STATUS_LABEL = {"prepared": "Vorbereitet", "applied": "Beworben", "confirmed": "Eingangsbestätigung",
                "interview": "Einladung", "second_interview": "Zweitgespräch", "offer": "Angebot",
                "rejected": "Absage", "withdrawn": "Zurückgezogen"}
FIELDS = {"company": 200, "position": 200, "link": 500, "channel": 100, "applied_on": 10, "status": 20,
          "salary_wish": 60, "contact": 200, "contact_email": 200, "next_step": 300, "appointment": 16, "notes": 5000}
EXPORT = ("company", "position", "status", "applied_on", "channel", "link", "contact", "contact_email",
          "salary_wish", "next_step", "appointment", "notes")
EXPORT_HEAD = ("Firma", "Stelle", "Status", "Beworben am", "Weg", "Link", "Kontakt", "E-Mail",
               "Gehaltswunsch", "Nächster Schritt", "Termin", "Notizen")


def clean(form) -> dict:
    """Validated fields from a form. Raises ValueError with a message for the user."""
    out = {}
    for key, limit in FIELDS.items():
        value = str(form.get(key, "") or "").strip()
        if len(value) > limit or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
            raise ValueError(f"{key}: zu lang oder ungültige Zeichen")
        out[key] = value
    if not out["company"] or not out["position"]:
        raise ValueError("Firma und Stelle sind Pflicht")
    if out["link"] and not re.fullmatch(r"https?://[^\s<>\"']{3,}", out["link"]):
        raise ValueError("Link: nur http(s)-Adressen")
    if out["status"] not in STATUSES:
        raise ValueError("Status unbekannt")
    if out["applied_on"]:
        try:
            dt.date.fromisoformat(out["applied_on"])
        except ValueError:
            raise ValueError("Beworben am: Datum ungültig") from None
    if out["appointment"]:
        try:
            when = dt.datetime.fromisoformat(out["appointment"])
            if not 2000 <= when.year <= 2100:
                raise ValueError
            out["appointment"] = when.strftime("%Y-%m-%dT%H:%M")
        except ValueError:
            raise ValueError("Termin: Datum/Uhrzeit ungültig") from None
    return out


def event(store, application_id: int, text: str) -> None:
    store.x("INSERT INTO events(application_id,at,text) VALUES(?,?,?)", (application_id, now(), text[:500]))


def save(store, data: dict, application_id: int | None = None, job_id: int | None = None) -> int:
    if application_id:
        old = store.one("SELECT status FROM applications WHERE id=?", (application_id,))
        sets = ",".join(f"{k}=?" for k in data)
        store.x(f"UPDATE applications SET {sets},updated=? WHERE id=?", (*data.values(), now(), application_id))
        if old and old["status"] != data.get("status", old["status"]):
            event(store, application_id, f"Status: {STATUS_LABEL[old['status']]} → {STATUS_LABEL[data['status']]}")
        return application_id
    cols = ",".join(data)
    marks = ",".join("?" for _ in data)
    new_id = store.x(f"INSERT INTO applications({cols},job_id,created,updated) VALUES({marks},?,?,?)",
                     (*data.values(), job_id, now(), now()))
    event(store, new_id, f"Angelegt ({STATUS_LABEL[data.get('status', 'prepared')]})")
    return new_id


def set_status(store, application_id: int, status: str, reason: str) -> None:
    old = store.one("SELECT status FROM applications WHERE id=?", (application_id,))
    store.x("UPDATE applications SET status=?,updated=? WHERE id=?", (status, now(), application_id))
    event(store, application_id, f"Status: {STATUS_LABEL[old['status']]} → {STATUS_LABEL[status]} ({reason})")


def rows(store, status: str = "", search: str = "") -> list:
    found = store.q("SELECT * FROM applications ORDER BY COALESCE(NULLIF(applied_on,''),created) DESC, id DESC")
    needle = search.strip().casefold()  # in Python: SQLite's LIKE ignores case for ASCII only
    return [r for r in found if (not status or r["status"] == status)
            and (not needle or needle in " ".join(str(r[k] or "") for k in ("company", "position", "contact", "notes")).casefold())]


FOLLOWED_UP = "Nachgefasst"


def due(store, days: int) -> list:
    """Sent applications nothing has happened to for `days` days, oldest first. 0 switches it off."""
    if days <= 0:
        return []
    limit = (dt.date.today() - dt.timedelta(days=min(days, 3650))).isoformat()
    return store.q(
        "SELECT * FROM (SELECT a.*, substr(COALESCE("
        "(SELECT MAX(at) FROM events e WHERE e.application_id=a.id AND e.text=?), NULLIF(a.applied_on,''), a.created),"
        "1,10) since FROM applications a WHERE a.status IN ('applied','confirmed') AND a.appointment='') "
        "WHERE since<=? ORDER BY since", (FOLLOWED_UP, limit))


def stats(store) -> dict:
    """Shares of the sent applications that got an answer or an invitation. An invitation counts even when a
    rejection followed, so the history is read, not only the current status."""
    invited = {r["application_id"] for r in store.q(
        "SELECT application_id FROM events WHERE text LIKE 'Status: % → Einladung%' "
        "OR text LIKE 'Status: % → Zweitgespräch%' OR text LIKE 'Status: % → Angebot%'")}
    sent = answered = interviews = 0
    for r in store.q("SELECT id, status, applied_on FROM applications"):
        hit = r["id"] in invited or r["status"] in ("interview", "second_interview", "offer")
        if r["status"] == "prepared" or (r["status"] == "withdrawn" and not r["applied_on"]):
            continue
        sent += 1
        interviews += hit
        answered += hit or r["status"] == "rejected"
    percent = lambda n: round(100 * n / sent) if sent else 0  # noqa: E731
    return {"sent": sent, "answered": percent(answered), "interviews": percent(interviews)}


def _cell(value: str) -> str:
    # Spreadsheet programs run cells starting with these characters as formulas.
    value = str(value or "")
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def _export_rows(store, label=lambda s: s):
    for r in rows(store):
        yield [_cell(label(STATUS_LABEL[r[k]]) if k == "status" else r[k]) for k in EXPORT]


def to_csv(store, label=lambda s: s) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow([label(h) for h in EXPORT_HEAD])
    writer.writerows(_export_rows(store, label))
    return "\ufeff" + buf.getvalue()  # BOM so Excel reads UTF-8


IMPORT_MAX_ROWS = 5000


def from_csv(store, data: bytes, label=lambda s: s) -> tuple[int, int, list]:
    """Import a CSV with the columns of the export (German or English head, `;` or `,`, any order).
    Returns (imported, already there, problems). `label` translates to English."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")  # "CSV" as Excel saves it on Windows
    head_line = text.split("\n", 1)[0]
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=max(";,\t", key=head_line.count))
    names = {name.casefold(): key for key, head in zip(EXPORT, EXPORT_HEAD) for name in (key, head, label(head))}
    states = {name.casefold(): key for key, text_ in STATUS_LABEL.items() for name in (key, text_, label(text_))}
    try:
        lines = list(reader)
    except csv.Error:
        return 0, 0, ["Die Datei ist keine lesbare CSV."]
    columns = [names.get(h.strip().casefold()) for h in lines[0]] if lines else []
    if "company" not in columns or "position" not in columns:
        return 0, 0, ["Kopfzeile braucht mindestens die Spalten Firma und Stelle."]
    key = lambda d: (d["company"].casefold(), d["position"].casefold(), d["applied_on"])  # noqa: E731
    known = {key(r) for r in store.q("SELECT company, position, applied_on FROM applications")}
    added = skipped = 0
    problems = []
    for number, line in enumerate(lines[1:IMPORT_MAX_ROWS + 1], start=2):
        if not any(cell.strip() for cell in line):
            continue
        form = {}
        for column, value in zip(columns, line):
            if column:
                # The export puts an apostrophe in front of cells a spreadsheet would run as formula.
                if value[:1] == "'" and value[1:2] in ("=", "+", "-", "@", "\t", "\r"):
                    value = value[1:]
                form[column] = value.strip()
        status = form.get("status", "")
        form["status"] = states.get(status.casefold(), status) or "applied"
        date = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", form.get("applied_on", ""))
        if date:
            form["applied_on"] = f"{date[3]}-{int(date[2]):02d}-{int(date[1]):02d}"
        try:
            clean_row = clean(form)
        except ValueError as e:
            problems.append(f"Zeile {number}: {e}")
            continue
        if key(clean_row) in known:
            skipped += 1
            continue
        known.add(key(clean_row))
        save(store, clean_row)
        added += 1
    if len(lines) - 1 > IMPORT_MAX_ROWS:
        problems.append(f"Nur die ersten {IMPORT_MAX_ROWS} Zeilen wurden gelesen.")
    return added, skipped, problems


def to_xlsx(store, label=lambda s: s) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    book = Workbook()
    sheet = book.active
    sheet.title = "Tracker"
    sheet.append([label(h) for h in EXPORT_HEAD])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for line in _export_rows(store, label):
        sheet.append(line)
    sheet.freeze_panes = "A2"
    for column, width in zip("ABCDEFGHIJKL", (26, 34, 20, 13, 12, 40, 22, 28, 15, 30, 17, 50)):
        sheet.column_dimensions[column].width = width
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


def _ics_text(value: str) -> str:
    value = str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return re.sub(r"\r?\n", "\\\\n", value)


def to_ics(applications: list) -> str:
    """Calendar with one hour per appointment, floating local time (no time zone guessing)."""
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//bewerbungslotse//DE", "CALSCALE:GREGORIAN"]
    for a in applications:
        if not a["appointment"]:
            continue
        try:
            start = dt.datetime.fromisoformat(a["appointment"])
            end = start + dt.timedelta(hours=1)
        except (ValueError, OverflowError):
            continue
        lines += ["BEGIN:VEVENT", f"UID:bewerbungslotse-{a['id']}-{zlib.crc32(str(a['created']).encode()):08x}@local", f"DTSTAMP:{stamp}",
                  f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}",
                  f"SUMMARY:{_ics_text('Gespräch: ' + a['company'] + ' – ' + a['position'])}",
                  f"DESCRIPTION:{_ics_text((a['contact'] + ' ' + a['link'] + ' ' + a['next_step']).strip())}",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
