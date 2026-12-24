"""Recognise replies to applications: confirmation, rejection, interview invitation, action needed."""
import re
from email.utils import parseaddr

from .scoring import norm_company

# Only unambiguous invitation wording: a bare "Gespräch", "Termin" or "Vorstellungsgespräch" also shows up in
# receipts that describe the process and in replies about a past interview.
INTERVIEW = re.compile(
    r"einladung (zu[mr]?|für) .{0,40}(gespräch|interview|kennenlernen|videocall|telefonat|call)|"
    r"(zu|zum|für) (ein(em|en)? )?([\w-]+ )?(vorstellungs|kennenlern|bewerbungs)gespräch|"
    r"(zu|zum|für) (ein(em|en)? )?([\w-]+ )?telefoninterview|zu einem ([\w-]+ )?gespräch .{0,40}einladen|"
    r"(vorstellungs|kennenlern)gespräch (am|um|vereinbaren)|terminvorschl[aä]g|"
    r"(zum|ein|zu einem) (video-?|telefon-?)?interview|interview (mit|am|vereinbaren)|"
    r"(laden|möchten) (sie|dich) .{0,40}(ein\b|kennenlernen)|(gerne|gern) .{0,30}kennenlernen|"
    r"zeit für ein(en)? ([\w-]+ ){0,2}(telefonat|gespräch|kennenlernen|call|austausch|interview)|"
    r"(wählen|wähle|buchen|buche) .{0,60}(termin|slot)|"
    r"invit(e you|ation) to .{0,40}(interview|call)|"
    r"(schedule|set up|arrange) (an?|your) ([\w-]+ ){0,3}(interview|call|chat|meeting)|"
    r"available for an? ([\w-]+ ){0,2}(call|interview|chat)|"
    r"would like to (invite|meet) you|(pick|book|choose) a (time ?)?slot|book a (time|call)", re.I | re.S)

# Sentences that only describe the process ("bei Eignung laden wir Sie ein") or look back on a past interview.
NOT_AN_INVITATION = re.compile(
    r"bei (eignung|interesse|passung)|sollte[nst]* |falls |\bggf\b|gegebenenfalls|wenn (ihr|dein|sie|du|wir)|passt es|"
    r"passt (ihr|dein)|überzeugt uns|\bablauf\b|\bprozess\b|\bprocess\b|\bsteps?\b|nicht wahrnehmen|absagen|\bschade\b|"
    r"\bcancel|if there|shortlisted|(successful|suitable|selected) candidates|candidates will|"
    r"im nächsten schritt|im anschluss|nach (dem|unserem|ihrem)|"
    r"(danke|dank) für (das|ihr|dein|unser)e?[ns]? ([\w-]+ )?(gespräch|interview|kennenlernen|zeit)|"
    r"über eine einladung|einladung .{0,40}(freue|würde)|"  # the applicant's own letter, quoted without marks

    r"\bif (your|we|you)\b|\bmay\b|\bmight\b|after (the|our|your)|thank you for (the|your time)|next step", re.I)

# A lone "leider" or "Absage" is not a rejection: "leider nicht erreichbar", "kann leider nicht weiter bearbeitet
# werden, bis Sie Ihre E-Mail bestätigen", "eine Absage erhalten Sie ebenfalls per Mail".
REJECTION = re.compile(
    r"(ihnen|dir|euch)\b[^.!?]{0,40}(keine positive|eine absage|\babsagen)|absage (auf|zu) (ihre|deine)[rn]? bewerbung|"
    r"(sie|dich|bewerbung)\b[^.!?]{0,60}nicht (weiter )?berücksichtig|nicht in die engere (aus)?wahl|"
    r"(anderweitig|intern) (besetzt|vergeben|entschieden)|wahl .{0,20}nicht auf (sie|dich) gefallen|"
    r"nicht mit (dir|ihnen) weiter(zu)?machen|"
    r"(mit|für) ([\w-]+ )?andere[nrms]? (kandidat|bewerber|person)\w*[^.!?]{0,60}"
    r"(entschieden|fortsetzen|fortzusetzen|weiter(zu)?(machen|gehen|arbeiten)|weiterverfolgen)|mit jemand anderem|"
    r"gegen (ihre|deine) bewerbung entschieden|"
    r"(leider|bedauer\w*)\b.{0,120}\b(nicht|kein\w*)\b.{0,60}(anbieten|berücksichtigen|weiterverfolgen|weiterführen|"
    r"fortsetzen|fortführen|positiv\w*|zusage|geklappt|in frage)|kein\w* positiven bescheid|"
    r"passt (ihr|dein) profil (leider )?nicht|"
    r"(prozess|verfahren|bewerbung)\w* .{0,40}nicht (weiterführen|fortsetzen|fortführen|weiterverfolgen)|"
    r"nicht weiter ?(verfolg|berücksichtig|im (auswahl|bewerbungs)(prozess|verfahren))|"
    r"(stelle|position) (wurde |ist )?(bereits |inzwischen )?(besetzt|vergeben)|"
    r"unfortunately.{0,120}(not (be )?(moving|proceed\w*|able to offer|selected|successful|progress\w*)|"
    r"other candidates?|unable to offer|decided (not|against))|we regret|not (be )?(moving|proceed\w*) forward|"
    r"(pursue|proceed with|move (forward|ahead) with|continue with) (an)?other (applicants?|candidates?)|"
    r"position has been filled", re.I | re.S)
REJECTION_SUBJECT = re.compile(r"^\W*absage\W*$|\babsage\b.{0,40}bewerbung|bewerbung.{0,40}\babsage\b", re.I)
# Not a decision: a condition, an interim notice ("noch keine Zusage"), or talk about an appointment.
NO_DECISION = re.compile(r"^\W*(sollte[nst]?|falls|wenn|if|should)\b|\bnoch (kein\w*|nicht)\b|\bnot yet\b|"
                         r"\btermin\w*|\buhrzeit|\bappointment|\bslot\b", re.I)
# Where the sender starts quoting. The applicant's own letter asks for "eine Einladung zum Gespräch":
# quoted, that sentence must not count as the company's answer.
QUOTE = re.compile(r"^[ \t]*(>|-{2,} ?(urspr|original|weitergeleitet|forwarded)|(von|from|gesendet|sent): .*(@|\d{4})|"
                   r"(am|on) .{5,120}(schrieb|wrote)\b.*$)", re.I | re.M)

CONFIRMATION = re.compile(
    r"eingangsbestätigung|bewerbung (ist |haben wir |wurde )?(bei uns )?(eingegangen|erhalten|übermittelt)|"
    r"vielen dank für (ihre|deine) bewerbung|(ihre|deine) (bewerbung|unterlagen|bewerbungsunterlagen) .{0,40}(erhalten|eingegangen)|"
    r"(dich|sie) bei uns beworben|freuen uns .{0,30}(dein|ihr)e?[sn]? (interesse|bewerbung)|"
    r"(we )?(have )?received your application|thank you for (your application|applying)|application (was )?received",
    re.I | re.S)

# The applicant has to do something before the application counts (confirm address, finish profile, send a file).
ACTION = re.compile(
    r"(e-?mail(-adresse)?|registrierung|konto|account|profil|anmeldung) .{0,40}(bestätigen|verifizieren|aktivieren|vervollständigen)|"
    r"bestätig\w* (sie |du )?(bitte )?(ihre|deine) (e-?mail|registrierung|anmeldung)|"
    r"bitte .{0,60}(vervollständig|bestätig)\w*|bestätigungs(link|code)|benötigen wir (noch|zusätzlich)|"
    r"(confirm|verify) your (e-?mail|account|registration)|complete your (application|profile)|"
    r"(sonst|andernfalls|ansonsten|ohne (diese )?bestätigung|otherwise) .{0,100}(nicht weiter bearbeit|nicht bearbeit|not be processed|gelöscht|deleted)",
    re.I | re.S)

AUTO_REPLY = re.compile(r"^\s*(automatische antwort|automatic reply|auto(matic)?[- ]?reply|abwesenheit|out of office)", re.I)
REPLY = re.compile(r"^\s*(re|aw|antw|fwd?|wg)\s*:", re.I)

KINDS = ("interview", "rejection", "confirmation", "action", "other")


# "am 8. Januar" and "12. 01." are no sentence ends, "am 12.01. Leider ..." is one.
_AFTER_DAY = r"\d|jan|feb|mär|mar|apr|mai|may|jun|jul|aug|sep|okt|oct|nov|dez|dec|kalenderwoche|kw\b|quartal|etage|stock|og\b|uhr"
SENTENCE_END = re.compile(r"(?:(?<=[!?])|(?<=\.)(?<!\d\.)|(?<=\d\.)(?!\s+(?:(?i:" + _AFTER_DAY + r"))))\s+(?=[A-ZÄÖÜ0-9])|\n+")


def _sentences(text: str) -> list:
    # Plain-text mails are hard-wrapped, so a single line break is no sentence end.
    flat = re.sub(r"[ \t]*\n[ \t]*(?!\n)", " ", text)
    return [s for s in SENTENCE_END.split(flat) if s.strip()]


def classify(subject: str, text: str) -> str:
    subject, text = subject or "", (text or "").replace("\r\n", "\n").replace("\r", "\n")
    quote = QUOTE.search(text)
    text = (text[:quote.start()] if quote else text)[:6000]
    if AUTO_REPLY.search(subject):
        return "other"
    # The subject of a reply quotes the applicant's own words ("Re: Vorstellungsgespräch am ..."): only the text counts.
    reply = bool(REPLY.search(subject))
    sentences = _sentences(text if reply else f"{subject}.\n\n{text}")
    # A clear rejection wins over everything else: such mails often start with thanks for the application
    # or for an interview that already took place.
    if (not reply and REJECTION_SUBJECT.search(subject)) or any(
            REJECTION.search(s) and not NO_DECISION.search(s) for s in sentences):
        return "rejection"
    if any(INTERVIEW.search(s) and not NOT_AN_INVITATION.search(s) for s in sentences):
        return "interview"
    whole = " ".join(sentences)
    if ACTION.search(whole):
        return "action"
    if CONFIRMATION.search(whole):
        return "confirmation"
    return "other"


def _domain(value: str) -> str:
    value = value.lower()
    host = value.rsplit("@", 1)[-1] if "@" in value else re.sub(r"^https?://", "", value).split("/")[0]
    parts = host.split(".")
    if len(parts) < 2:
        return ""
    # "firma.co.uk": the registered name is three labels long
    wide = len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "net", "ac", "gv", "or",
                                                                      "gov", "edu", "ne", "go")
    return ".".join(parts[-3:] if wide else parts[-2:])


# Mail providers, application platforms and job portals send for many companies: their domain says nothing
# about the company.
SHARED_DOMAINS = {"gmail.com", "googlemail.com", "gmx.de", "gmx.net", "web.de", "outlook.com", "hotmail.com", "yahoo.com",
                  "t-online.de", "icloud.com", "personio.de", "personio.com", "join.com", "greenhouse.io", "lever.co",
                  "workday.com", "myworkdayjobs.com", "smartrecruiters.com", "softgarden.io", "recruitee.com",
                  "successfactors.eu", "successfactors.com", "arbeitsagentur.de", "arbeitnow.com", "icims.com",
                  "teamtailor.com", "d-vinci.de", "rexx-systems.com", "linkedin.com", "xing.com", "stepstone.de",
                  "indeed.com", "indeed.de", "monster.de", "glassdoor.com", "glassdoor.de", "kununu.com",
                  "germantechjobs.de", "workable.com", "ashbyhq.com", "bamboohr.com", "onlyfy.jobs", "jobware.de",
                  "outlook.de", "hotmail.de", "live.com", "live.de", "yahoo.de", "posteo.de", "mailbox.org", "proton.me",
                  "protonmail.com", "aol.com", "freenet.de", "mail.de", "me.com", "stellenanzeigen.de", "meinestadt.de",
                  "heyjobs.co", "heyjobs.de", "softgarden.de", "dvinci-hr.com", "jobs.de", "kimeta.de", "jobvector.de",
                  "yourfirm.de", "karriere.at", "jobs.ch", "get-in-it.de", "honeypot.io", "welcometothejungle.com",
                  "gmx.at", "gmx.ch", "gmx.com", "hotmail.co.uk", "yahoo.co.uk", "outlook.at", "arcor.de", "tuta.io",
                  "tutanota.com", "pm.me", "msn.com", "bluewin.ch", "online.de", "web.com", "mail.com", "email.de",
                  "vodafone.de", "o2online.de", "kabelmail.de", "unitybox.de", "1und1.de", "ionos.de", "zoho.com",
                  "fastmail.com", "hey.com", "umantis.com", "hr4you.org", "de.com", "eu.com", "onmicrosoft.com",
                  "haufe-umantis.com", "concludis.de", "jobbase.io", "coveto.de", "hr-manager.net", "talention.com"}


NO_COMPANY = "Unbekannt"  # stands in for the name when an ad has none


def match_application(from_header: str, subject: str, text: str, applications: list):
    """(application, sure) for the application a mail belongs to, or (None, False) when nothing fits.

    `sure` is True only when the sender's domain is the one the application was written to. The domain of the
    job link, a company name in the display name or in the subject are hints: shown, but they never change a
    status. With several applications at one company the position has to appear in the mail."""
    name, addr = parseaddr(from_header or "")
    sender = _domain(addr)
    head = norm_company(f"{name} {subject}")
    body = norm_company((text or "")[:1500])
    hits = []
    for app in applications:
        # The stand-in is an everyday word: matching it would pull private mails into the database.
        company = "" if app["company"] == NO_COMPANY else norm_company(app["company"])
        contact = (app["contact_email"] or "").strip().lower()
        # On a shared domain (free mail, application platform) only the very same address counts.
        if contact and addr.lower() == contact or (sender and sender not in SHARED_DOMAINS and sender == _domain(contact)):
            hits.append((3, app))
        elif sender and sender not in SHARED_DOMAINS and sender == _domain(app["link"] or ""):
            hits.append((2, app))
        elif len(company) >= 4 and company in head:
            hits.append((2, app))
        elif len(company) >= 6 and company in body:
            hits.append((1, app))
    if not hits:
        return None, False
    best = max(h[0] for h in hits)
    top = [a for score, a in hits if score == best]
    if len(top) == 1:
        return top[0], best == 3
    haystack = f"{subject} {text or ''}".lower()
    named = [a for a in top if len(a["position"] or "") >= 4 and a["position"].lower() in haystack]
    return (named[0], best == 3) if len(named) == 1 else (top[0], False)


# Status changes a mail may trigger. Anything else only adds a history entry.
ALLOWED = {
    "confirmation": {"applied": "confirmed"},
    # An invitation after a rejection happens (rejection sent by mistake, another opening): do not hide it.
    "interview": {"applied": "interview", "confirmed": "interview", "rejected": "interview"},
    "rejection": {"applied": "rejected", "confirmed": "rejected", "interview": "rejected",
                  "second_interview": "rejected"},
}


def new_status(kind: str, current: str) -> str | None:
    return ALLOWED.get(kind, {}).get(current)
