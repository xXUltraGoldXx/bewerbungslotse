"""Example data for a first look and for the screenshots. All names are made up."""
import datetime as dt
import json

from . import tracker
from .store import now


def fill(store) -> bool:
    if store.q("SELECT 1 FROM jobs LIMIT 1") or store.q("SELECT 1 FROM applications LIMIT 1") or store.get("profile.name"):
        return False
    for key, value in {
        "profile.name": "Kim Beispiel", "profile.email": "kim@example.org", "profile.phone": "01234 567890",
        "profile.address": "Musterweg 1, 12345 Musterstadt",
        "profile.headline": "Backend-Entwicklerin mit acht Jahren Erfahrung in Python und PostgreSQL.",
        "profile.summary": "Ich baue Web-Anwendungen und Schnittstellen, die im Betrieb wenig Arbeit machen. "
                           "Zuletzt habe ich ein Abrechnungssystem von einem Monolithen in Dienste zerlegt.",
        "profile.experience": "2021–heute | Senior Backend-Entwicklerin | Muster Software GmbH | Abrechnung, Schnittstellen, Betrieb\n"
                              "2017–2021 | Entwicklerin | Beispiel Systems AG | Kundenportal mit Django",
        "profile.education": "2014–2017 | Fachinformatikerin Anwendungsentwicklung | IHK Musterstadt",
        "profile.skills": "Sprachen: Python, SQL, TypeScript\nWerkzeuge: Django, FastAPI, PostgreSQL, Docker",
        "profile.languages": "Deutsch (Muttersprache), Englisch (fließend)",
        "search.keywords": "Python Entwickler\nBackend Entwickler", "search.must": "Python",
        "search.nice": "Django\nPostgreSQL\nDocker", "search.exclude_title": "Praktikum\nWerkstudent\nJunior",
        "search.remote": "some", "salary.min": "55000", "salary.wish": "68.000",
    }.items():
        store.set(key, value)

    text = ("Wir suchen Verstärkung für unser Plattform-Team.\n\nDeine Aufgaben\n- Schnittstellen mit Python und Django bauen\n"
            "- PostgreSQL-Datenbanken pflegen\n- Betrieb mit Docker\n\nWir bieten\n- Homeoffice an drei Tagen pro Woche\n"
            "- 30 Tage Urlaub\n\nBewerbung an jobs@nordlicht.example")
    jobs = [
        ("Senior Python Entwickler (m/w/d)", "Nordlicht Logistik GmbH", "Hamburg", "Arbeitsagentur", 5, 11, "65000–78000 €", "jobs@nordlicht.example",
         ["+3 Python im Titel", "+2 Django", "+1 PostgreSQL", "+1 Docker", "+2 Homeoffice: ja", "+1 Gehalt passt"], "new"),
        ("Backend Entwickler Python/Django", "Fabelwerk Medien AG", "Köln", "Personio (fabelwerk)", 4, 8, "", "",
         ["+3 Python im Titel", "+2 Django", "+1 Docker", "+2 Homeoffice: ja"], "new"),
        ("Softwareentwickler Schnittstellen", "Hafenkante Energie eG", "Bremen", "Arbeitsagentur", 3, 4, "58000–66000 €", "karriere@hafenkante.example",
         ["+1 Python im Text", "+1 PostgreSQL", "+2 Homeoffice: ja"], "new"),
        ("Python Developer (remote)", "Tidewater Analytics", "Remote", "Arbeitnow", 4, 7, "", "",
         ["+3 Python im Titel", "+1 Docker", "+2 Homeoffice: ja", "+1 PostgreSQL"], "drafted"),
        ("Fullstack Entwickler", "Kranich Versicherungen", "München", "Feed (jobs.kranich.example)", 2, 1, "", "",
         ["+2 Homeoffice: ja", "-1 kein Treffer", "kein Pflicht-Stichwort gefunden (Fit höchstens 2)"], "new"),
        ("Werkstudent Python", "Elbtal Robotik", "Dresden", "Arbeitsagentur", 1, 0, "", "", [], "excluded"),
    ]
    ids = []
    for i, (title, company, place, source, fit, points, salary, mail, reasons, state) in enumerate(jobs):
        ids.append(store.x(
            "INSERT INTO jobs(uid,source,company,title,url,location,posted,salary,text,email,remote,fit,rule_fit,points,reasons,"
            "excluded,state,found_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"demo{i}", source, company, title, f"https://jobs.example.org/{i}", place,
             (dt.date.today() - dt.timedelta(days=i)).isoformat(), salary, text, mail, int(place == "Remote"), fit, fit, points,
             json.dumps(reasons, ensure_ascii=False), "Titel enthält „Werkstudent“" if state == "excluded" else "",
             state, now())))
    store.x("INSERT INTO drafts(job_id,to_addr,subject,body,created) VALUES(?,?,?,?,?)",
            (ids[3], "", "Bewerbung als Python Developer (remote)",
             "Guten Tag,\n\nIhre Ausschreibung „Python Developer (remote)“ passt gut zu dem, was ich suche. "
             "Backend-Entwicklerin mit acht Jahren Erfahrung in Python und PostgreSQL.\n\n"
             "Über eine Einladung zum Gespräch freue ich mich.\n\nMit freundlichen Grüßen\nKim Beispiel", now()))

    day = lambda n: (dt.date.today() - dt.timedelta(days=n)).isoformat()  # noqa: E731
    soon = (dt.datetime.now() + dt.timedelta(days=3)).replace(hour=10, minute=30).strftime("%Y-%m-%dT%H:%M")
    apps = [
        ("Seestern Software GmbH", "Backend-Entwicklerin Python", "interview", day(12), "E-Mail", soon, "Videogespräch vorbereiten", "bewerbung@seestern.example"),
        ("Leuchtfeuer Digital AG", "Senior Developer", "confirmed", day(18), "Portal", "", "Auf Antwort warten", ""),
        ("Wattwurm Hosting", "Python Engineer", "applied", day(2), "E-Mail", "", "Auf Antwort warten", "jobs@wattwurm.example"),
        ("Deichgraf Consulting", "Softwareentwicklerin", "rejected", day(20), "E-Mail", "", "", "hr@deichgraf.example"),
        ("Möwe Mobility", "Backend Developer", "prepared", "", "Portal", "", "Unterlagen hochladen", ""),
    ]
    app_ids = []
    for company, position, status, applied, channel, appointment, step, mail in apps:
        app_ids.append(tracker.save(store, {"company": company, "position": position, "status": status, "applied_on": applied,
                                            "channel": channel, "appointment": appointment, "next_step": step,
                                            "contact_email": mail, "link": "https://jobs.example.org/a", "salary_wish": "68.000"}))
    tracker.event(store, app_ids[0], "Status: Eingangsbestätigung → Einladung (Mail: Einladung zum Kennenlerngespräch)")
    mails = [
        ("interview", "Einladung zum Kennenlerngespräch", "Seestern Software <bewerbung@seestern.example>", app_ids[0],
         "Guten Tag, wir möchten Sie gerne kennenlernen und laden Sie zu einem Videogespräch ein."),
        ("confirmation", "Eingangsbestätigung Ihrer Bewerbung", "Leuchtfeuer Digital <noreply@leuchtfeuer.example>", app_ids[1],
         "Vielen Dank für Ihre Bewerbung. Wir melden uns in den nächsten zwei Wochen."),
        ("action", "Bitte bestätigen Sie Ihre E-Mail-Adresse", "Karriereportal <portal@moewe.example>", app_ids[4],
         "Ohne Bestätigung kann Ihre Bewerbung leider nicht weiter bearbeitet werden."),
        ("rejection", "Ihre Bewerbung bei Deichgraf Consulting", "Deichgraf HR <hr@deichgraf.example>", app_ids[3],
         "Leider müssen wir Ihnen mitteilen, dass wir uns für andere Kandidaten entschieden haben."),
    ]
    for i, (kind, subject, sender, app_id, snippet) in enumerate(mails):
        store.x("INSERT INTO mails(msgid,from_addr,subject,date,kind,application_id,snippet,seen_at) VALUES(?,?,?,?,?,?,?,?)",
                (f"<demo{i}@example>", sender, subject, day(i), kind, app_id, snippet, now()))
    store.log("Suche: 41 gefunden, 6 neu, 5 passend, 3 mit Fit 4–5, 0 Quellenfehler")
    store.log("Postfach: 23 gelesen, 4 zu Bewerbungen, 2 Status geändert")
    return True
