"""German is the source language of the interface; this table holds the English texts."""

EN = {
    # navigation and common
    "Übersicht": "Overview", "Stellen": "Jobs", "Tracker": "Tracker", "Postfach": "Inbox",
    "Lebenslauf": "CV", "Einstellungen": "Settings", "Protokoll": "Log", "Abmelden": "Sign out",
    "Speichern": "Save", "Löschen": "Delete", "Zurück": "Back", "Öffnen": "Open", "Ja": "Yes", "Nein": "No",
    "Gespeichert.": "Saved.", "Nicht gefunden.": "Not found.",
    # login / setup
    "Anmelden": "Sign in", "Passwort": "Password", "Passwort wiederholen": "Repeat password",
    "Einrichtung": "Setup", "Passwort festlegen": "Set password",
    "Lege ein Passwort für die Oberfläche fest. Es gibt genau ein Konto.":
        "Choose a password for the interface. There is exactly one account.",
    "Mindestens 10 Zeichen.": "At least 10 characters.",
    "Die Passwörter stimmen nicht überein.": "The passwords do not match.",
    "Das Passwort ist zu kurz (mindestens 10 Zeichen).": "The password is too short (at least 10 characters).",
    "Falsches Passwort.": "Wrong password.",
    "Zu viele Fehlversuche. Bitte in ein paar Minuten erneut versuchen.":
        "Too many failed attempts. Please try again in a few minutes.",
    "Sitzung abgelaufen, bitte erneut versuchen.": "Session expired, please try again.",
    "Passwort geändert. Bitte neu anmelden.": "Password changed. Please sign in again.",
    # dashboard
    "Neue Stellen": "New jobs", "davon Fit 4–5": "of these fit 4–5", "Offene Entwürfe": "Open drafts",
    "Bewerbungen": "Applications", "Laufend": "In progress", "Nächste Termine": "Upcoming appointments",
    "Keine Termine eingetragen.": "No appointments yet.", "Letzte Läufe": "Recent runs",
    "Suche starten": "Run search", "Postfach lesen": "Read inbox",
    "Lauf gestartet. Das Ergebnis steht gleich im Protokoll.": "Run started. The result will show up in the log.",
    "Es läuft schon ein Lauf.": "A run is already in progress.",
    "Erste Schritte": "First steps",
    "Profil ausfüllen": "Fill in your profile", "Suchkriterien festlegen": "Set search criteria",
    "Mailkonto verbinden (optional)": "Connect your mail account (optional)",
    "Noch keine Einträge.": "Nothing here yet.",
    # jobs
    "Fit": "Fit", "Stelle": "Position", "Firma": "Company", "Ort": "Location", "Quelle": "Source",
    "Gefunden": "Found", "Alle": "All", "Neu": "New", "Entwurf": "Draft", "Beworben": "Applied",
    "Verworfen": "Dismissed", "Aussortiert": "Filtered out", "ab Fit": "fit from",
    "Filtern": "Filter", "Verwerfen": "Dismiss", "Zurückholen": "Restore",
    "Anschreiben entwerfen": "Draft cover letter", "In den Tracker (selbst beworben)": "Add to tracker (applied myself)",
    "Zur Anzeige": "View ad", "Bewertung": "Rating", "Gehalt": "Salary", "Veröffentlicht": "Posted",
    "Kontakt in der Anzeige": "Contact in the ad", "Aussortiert, weil": "Filtered out because",
    "Einschätzung der KI": "AI assessment", "Anzeigentext": "Ad text",
    "Keine Stellen. Lege Suchkriterien fest und starte die Suche.": "No jobs. Set your search criteria and run the search.",
    "In den Tracker eingetragen.": "Added to the tracker.",
    # drafts
    "An": "To", "Betreff": "Subject", "Text": "Text", "Anhänge": "Attachments",
    "Jetzt senden": "Send now", "Entwurf löschen": "Delete draft", "Entwurf gespeichert.": "Draft saved.",
    "Gesendet und im Tracker eingetragen.": "Sent and added to the tracker.",
    "Entwurf gelöscht.": "Draft deleted.", "Gesendet am": "Sent on",
    "Keine Anhänge hinterlegt. Unterlagen lassen sich in den Einstellungen hochladen.":
        "No attachments stored. Upload documents in the settings.",
    "Die Mail geht über dein eigenes Mailkonto an die Adresse oben. Vorher speichern, wenn du etwas geändert hast.":
        "The mail is sent through your own account to the address above. Save first if you changed anything.",
    # tracker
    "Neue Bewerbung": "New application", "Status": "Status", "Beworben am": "Applied on", "Weg": "Channel",
    "Link": "Link", "Kontakt": "Contact", "E-Mail": "E-mail", "Gehaltswunsch": "Salary expectation",
    "Nächster Schritt": "Next step", "Termin": "Appointment", "Notizen": "Notes", "Verlauf": "History",
    "Export CSV": "Export CSV", "Export Excel": "Export Excel", "Kalender (ICS)": "Calendar (ICS)",
    "Termin als ICS": "Appointment as ICS", "Bewerbung gelöscht.": "Application deleted.",
    "Bewerbung bearbeiten": "Edit application",
    "Vorbereitet": "Prepared", "Eingangsbestätigung": "Receipt confirmed", "Einladung": "Interview",
    "Zweitgespräch": "Second interview", "Angebot": "Offer", "Absage": "Rejection", "Zurückgezogen": "Withdrawn",
    "Firma und Stelle sind Pflicht": "Company and position are required",
    # inbox
    "Erkannt als": "Recognised as", "Von": "From", "Datum": "Date", "Bewerbung": "Application",
    "Handlung nötig": "Action needed", "Antwort": "Reply",
    "Hier erscheinen nur Mails, die zu einer Bewerbung im Tracker gehören. Das Postfach wird nur gelesen, andere Mails werden nicht gespeichert.":
        "Only mails that belong to an application in the tracker show up here. The mailbox is only read; other mails are not stored.",
    "Ob diese Mail verschickt wurde, ist offen. Sieh im Ordner „Gesendet“ deines Mailkontos nach. Nicht jeder Anbieter legt dort eine Kopie ab: Fehlt sie, heißt das nicht sicher, dass nichts rausging. Im Zweifel bei der Firma nachfragen statt ein zweites Mal senden.":
        "Whether this mail was sent is open. Look into the sent folder of your mail account. Not every provider keeps a copy there: if it is missing, that does not prove nothing went out. When in doubt, ask the company instead of sending a second time.",
    "Wurde verschickt: in den Tracker eintragen": "It was sent: add to tracker",
    "Nicht verschickt: zurück zum Entwurf": "Not sent: back to draft",
    "Versand unklar, bitte prüfen:": "Sending unclear, please check:",
    "Diese Mail wird gerade gesendet. Die Seite in einer Minute neu laden.": "This mail is being sent. Reload the page in a minute.",
    "Status aus erkannten Antworten selbst ändern": "Change the status from recognised replies",
    "An = Eingang, Absage und Einladung ändern den Status, wenn die Mail von der angeschriebenen Adresse kommt. Aus = die Mail steht nur im Verlauf. Die Erkennung arbeitet mit Wortmustern und kann danebenliegen.":
        "On = receipt, rejection and invitation change the status when the mail comes from the address you wrote to. Off = the mail only shows up in the history. Recognition works with word patterns and can be wrong.",
    # cv
    "Drucken oder als PDF speichern: Druckfunktion des Browsers (Strg+P).":
        "Print or save as PDF: use your browser's print function (Ctrl+P).",
    "Profil": "Profile", "Berufserfahrung": "Experience", "Ausbildung": "Education", "Kenntnisse": "Skills",
    "Sprachen": "Languages",
    # settings
    "Suche": "Search", "Quellen": "Sources", "Anschreiben": "Cover letter", "Mailkonto": "Mail account",
    "KI": "AI", "Telegram": "Telegram", "Automatik": "Automation", "Unterlagen": "Documents",
    "Sicherheit": "Security", "ist gesetzt": "is set", "gespeicherten Wert löschen": "delete stored value",
    "Verbindung testen": "Test connection", "SMTP-Verbindung steht.": "SMTP connection works.",
    "IMAP-Verbindung steht.": "IMAP connection works.", "Hochladen": "Upload", "PDF-Datei": "PDF file",
    "Anzeigename": "Display name", "wird angehängt": "is attached", "nicht anhängen": "do not attach",
    "anhängen": "attach", "Nur PDF-Dateien bis 8 MB.": "PDF files up to 8 MB only.",
    "Hochgeladen.": "Uploaded.", "Aktuelles Passwort": "Current password", "Neues Passwort": "New password",
    "Passwort ändern": "Change password",
    # settings fields
    "0 = nur von Hand.": "0 = manual only.", "3 bis 5.": "3 to 5.", "API-Adresse": "API address",
    "API-Schlüssel": "API key", "Absenderadresse": "Sender address",
    "Adresse (nur OpenAI-kompatibel)": "Address (OpenAI-compatible only)", "Anbieter": "Provider",
    "Anschrift": "Address",
    "Anzeigen mit niedrigerer Obergrenze fallen raus. Leer = keine Grenze.":
        "Ads with a lower upper bound are filtered out. Empty = no limit.",
    "Aus = jede Bewerbung geht erst nach deinem Klick raus. An = passende Stellen mit Mailadresse in der Anzeige werden ohne Rückfrage angeschrieben.":
        "Off = every application waits for your click. On = matching jobs with a mail address in the ad are contacted without asking.",
    "Ausgeschlossene Firmen": "Excluded companies", "Ausschluss im Titel": "Excluded title words",
    "Begrenzt die Kosten.": "Limits the cost.", "Bot-Token": "Bot token", "Chat-ID": "Chat ID",
    "Eigene Vorlage": "Custom template", "Eine Adresse je Zeile (https://…).": "One address per line (https://…).",
    "Eine Zeile je Abschluss: Zeitraum | Abschluss | Einrichtung": "One line per degree: period | degree | institution",
    "Eine Zeile je Begriff. Damit werden die Quellen abgefragt.": "One term per line. These are sent to the sources.",
    "Eine Zeile je Firma oder Namensteil.": "One company or part of a name per line.",
    "Eine Zeile je Firma: der Teil vor .jobs.personio.de, z. B. „beispielfirma“.":
        "One company per line: the part before .jobs.personio.de, e.g. \"examplecompany\".",
    "Eine Zeile je Gruppe, z. B. „Sprachen: Python, PHP“": "One group per line, e.g. \"Languages: Python, PHP\"",
    "Eine Zeile je Station: Zeitraum | Position | Firma | Aufgaben": "One line per job: period | position | company | tasks",
    "Eine Zeile je Wort. Ohne Treffer höchstens Fit 2.": "One word per line. Without a hit the fit is 2 at most.",
    "Für lokale Modelle meist nicht nötig.": "Usually not needed for local models.",
    "Geben Pluspunkte.": "Add points.", "Gehalt im Anschreiben nennen": "Mention salary in the cover letter",
    "Gehalts-Untergrenze (€ brutto/Jahr)": "Minimum salary (€ gross/year)",
    "Gehaltswunsch (€ brutto/Jahr)": "Salary expectation (€ gross/year)", "Homeoffice": "Remote work",
    "Höchstalter der Anzeigen in Tagen": "Maximum age of ads in days",
    "Höchstens bewertete Stellen je Lauf": "Maximum number of jobs rated per run", "Höchstens pro Tag": "At most per day",
    "IMAP-Benutzer": "IMAP user", "IMAP-Ordner": "IMAP folder", "IMAP-Passwort": "IMAP password",
    "IMAP-Port": "IMAP port", "IMAP-Server": "IMAP server",
    "Jobbörse der Bundesagentur für Arbeit": "Job board of the German Federal Employment Agency",
    "Kurzprofil (ein Satz)": "Headline (one sentence)",
    "Leer = Postfach wird nicht gelesen.": "Empty = the mailbox is not read.",
    "Leer = Standard des Anbieters.": "Empty = the provider's default.",
    "Leer = Standardvorlage. Platzhalter: {title} {company} {name} {phone} {headline} {summary} {salary}":
        "Empty = default template. Placeholders: {title} {company} {name} {phone} {headline} {summary} {salary}",
    "Leer = https://api.openai.com/v1 · Ollama lokal: http://localhost:11434/v1":
        "Empty = https://api.openai.com/v1 · local Ollama: http://localhost:11434/v1",
    "Leer = nur von Hand. Ist die Uhrzeit heute schon vorbei, startet die Suche gleich.": "Empty = manual only. If the time has already passed today, the search starts right away.", "Leer = wie SMTP.": "Empty = same as SMTP.",
    "Leer = überall.": "Empty = anywhere.", "Modell": "Model",
    "Nur dieser Chat bekommt Nachrichten und darf Knöpfe drücken.": "Only this chat receives messages and may press buttons.",
    "Ohne KI bewerten Regeln, Anschreiben kommen aus der Vorlage.": "Without AI, rules do the rating and letters come from the template.",
    "OpenAI-kompatibel (auch lokal: Ollama, LM Studio)": "OpenAI-compatible (also local: Ollama, LM Studio)",
    "Personio-Karriereseiten": "Personio career pages", "Pflicht-Stichwörter": "Required keywords",
    "Postfach lesen alle … Minuten": "Read inbox every … minutes", "RSS-/Atom-Feeds": "RSS/Atom feeds",
    "SMTP-Benutzer": "SMTP user", "SMTP-Passwort": "SMTP password", "SMTP-Port": "SMTP port",
    "SMTP-Server": "SMTP server", "SSL/TLS (465)": "SSL/TLS (465)", "STARTTLS (587)": "STARTTLS (587)",
    "Selbstversand ab Fit": "Self-sending from fit", "Selbstversand einschalten": "Enable self-sending",
    "Sprache": "Language", "Sprache der Oberfläche": "Interface language",
    "Steht im Anschreiben und oben im Lebenslauf.": "Used in the cover letter and at the top of the CV.",
    "Suchbegriffe": "Search terms", "Telefon": "Phone", "Tägliche Suche um": "Daily search at",
    "Umkreis in km": "Radius in km", "Verschlüsselung": "Encryption", "Vom BotFather.": "From BotFather.",
    "Wunsch-Stichwörter": "Nice-to-have keywords", "egal": "does not matter", "immer": "always",
    "keine KI": "no AI", "nie": "never", "nur remote": "remote only",
    "nur wenn die Anzeige danach fragt": "only if the ad asks for it", "teilweise gewünscht": "partly wanted",
    "z. B. Deutsch (Muttersprache), Englisch (fließend)": "e.g. German (native), English (fluent)",
    "z. B. Praktikum, Werkstudent, Junior": "e.g. internship, working student, junior",
    "Öffentliche Schnittstelle, ohne Konto.": "Public interface, no account needed.",
    "Über mich (ein Absatz)": "About me (one paragraph)",
    # manual job, follow-up, statistics, import
    "Stelle einfügen": "Add job ad", "Bewerten und speichern": "Rate and save",
    "Für Anzeigen aus Portalen, die die Suche nicht abfragt: Text hineinkopieren, bewerten, Anschreiben entwerfen. Der Link wird nur gespeichert, nicht abgerufen.":
        "For ads from portals the search does not query: paste the text, get it rated, draft the letter. The link is only stored, never fetched.",
    "Stelle aufgenommen und bewertet.": "Job added and rated.",
    "Diese Stelle ist schon in der Liste.": "This job is already in the list.",
    "Die Stelle braucht einen Titel.": "The job needs a title.",
    "Link": "Link", "Link: nur http(s)-Adressen": "Link: http(s) addresses only",
    "Nachfassen": "Follow up", "Seit längerem ohne Antwort.": "No answer for a while.", "Erledigt": "Done",
    "Als nachgefasst vermerkt.": "Marked as followed up.",
    "Nachfassen erinnern nach … Tagen": "Remind to follow up after … days",
    "Gilt für Beworben und Eingangsbestätigung ohne Termin. 0 = aus.":
        "Applies to Applied and Receipt confirmed without appointment. 0 = off.",
    "Verschickt": "Sent", "Antwort bekommen": "Got an answer", "Eingeladen": "Invited", "Suchen": "Search",
    "CSV importieren": "Import CSV", "Importieren": "Import",
    "Gleiche Spalten wie beim Export, mindestens Firma und Stelle. Vorhandene Einträge werden übersprungen.":
        "Same columns as the export, at least Company and Position. Existing entries are skipped.",
    "Bitte eine CSV-Datei bis 8 MB wählen.": "Please choose a CSV file up to 8 MB.",
    "Importiert": "Imported", "schon vorhanden": "already there", "Weitere Fehler": "More errors",
}


def translate(text: str, lang: str) -> str:
    return EN.get(text, text) if lang == "en" else text
