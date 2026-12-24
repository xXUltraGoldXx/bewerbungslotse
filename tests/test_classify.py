import pytest

from bewerbungslotse.classify import classify, match_application, new_status

CASES = [
    # The false alarm that started this rule set: a confirm-your-address mail booked as a rejection.
    ("Ihre Bewerbung", "Bitte bestätigen Sie Ihre E-Mail-Adresse über den folgenden Link. Ohne Bestätigung kann Ihre "
                       "Bewerbung leider nicht weiter bearbeitet werden.", "action"),
    ("Bitte bestätigen Sie Ihre E-Mail-Adresse", "Klicken Sie auf den Link.", "action"),
    ("Complete your application", "You are almost done.", "action"),
    ("Eingangsbestätigung Ihrer Bewerbung", "Vielen Dank. Im nächsten Schritt folgt ggf. ein Interview mit dem Team.", "confirmation"),
    ("Ihre Bewerbung bei uns", "Vielen Dank für Ihre Bewerbung, wir melden uns.", "confirmation"),
    ("Thank you for applying", "We have received your application.", "confirmation"),
    ("Ihre Bewerbung als Entwickler", "Leider müssen wir Ihnen mitteilen, dass wir uns für andere Kandidaten entschieden haben.", "rejection"),
    ("Ihre Bewerbung", "Nach sorgfältiger Prüfung können wir Ihre Bewerbung leider nicht berücksichtigen.", "rejection"),
    ("Absage", "Danke für Ihr Interesse.", "rejection"),
    ("Your application", "Unfortunately we will not be moving forward with your application.", "rejection"),
    ("Update", "Die Stelle wurde bereits besetzt.", "rejection"),
    ("Einladung zum Vorstellungsgespräch", "Wann passt es Ihnen?", "interview"),
    ("Ihre Bewerbung", "Wir möchten Sie gerne kennenlernen und schlagen folgende Termine vor.", "interview"),
    ("Next steps", "We would like to invite you to a first interview next week.", "interview"),
    ("Automatische Antwort: Ihre Bewerbung", "Ich bin leider nicht erreichbar und ab Montag zurück.", "other"),
    ("Newsletter", "Leider regnet es heute, aber unser Angebot bleibt.", "other"),
    ("Rückfrage", "Können Sie uns leider noch fehlende Zeugnisse nachreichen?", "other"),
    # found by the review: thanks in the subject, the real message in the body
    ("Vielen Dank für Ihre Bewerbung", "Leider haben wir uns für andere Kandidaten entschieden.", "rejection"),
    ("Thank you for applying", "Unfortunately we have decided to proceed with other candidates.", "rejection"),
    ("Vielen Dank für Ihre Bewerbung", "Wir laden Sie herzlich zu einem Vorstellungsgespräch am Dienstag ein.", "interview"),
    ("Ihre Bewerbung", "Danke für das Vorstellungsgespräch. Leider haben wir uns gegen Ihre Bewerbung entschieden.", "rejection"),
    ("Ihre Bewerbung", "Vielen Dank für Ihre Bewerbung. Bei Eignung laden wir Sie zu einem Vorstellungsgespräch ein.", "confirmation"),
    ("Eingangsbestätigung", "Wir haben Ihre Bewerbung erhalten. Passt es, folgt ein Interview mit dem Team.", "confirmation"),
    ("Ihre Bewerbung", "Wir würden Sie gerne in einem Videocall kennenlernen. Bitte bestätigen Sie einen der Termine.", "interview"),
    ("Ihre Bewerbung", "Wir bedauern, Ihnen keinen positiven Bescheid geben zu können.", "rejection"),
    ("Ihre Bewerbung", "Leider passt Ihr Profil nicht zu der Stelle.", "rejection"),
    ("Ihre Bewerbung", "Haben Sie diese Woche Zeit für ein kurzes Telefonat?", "interview"),
    ("Your application", "Please pick a slot in my calendar for a first chat.", "interview"),
    ("Einladung zur Weihnachtsfeier", "Wir feiern am Freitag.", "other"),
    ("Re: Interview", "Unfortunately I am not available on Tuesday, would Wednesday work?", "other"),
    ("Your application", "Thank you for your time in the interview. We will get back to you.", "other"),
]


@pytest.mark.parametrize("subject,text,kind", CASES)
def test_classify(subject, text, kind):
    assert classify(subject, text) == kind


APPS = [{"id": 1, "company": "Seestern Software GmbH", "position": "Dev", "contact_email": "bewerbung@seestern.example", "link": ""},
        {"id": 2, "company": "Leuchtfeuer Digital AG", "position": "Dev", "contact_email": "", "link": "https://karriere.leuchtfeuer.example/job/1"},
        {"id": 3, "company": "Wattwurm Hosting", "position": "Dev", "contact_email": "", "link": "https://wattwurm.jobs.personio.de/job/5"}]


def test_match_by_sender_domain():
    app, sure = match_application("HR <jobs@seestern.example>", "Hallo", "", APPS)
    assert app["id"] == 1 and sure
    assert match_application("x@mail.leuchtfeuer.example", "Hallo", "", APPS)[0]["id"] == 2


def test_match_by_company_name_and_shared_platform():
    # personio.de sends for many companies: the domain alone must not match, the name does.
    assert match_application("noreply@personio.de", "Deine Bewerbung", "", APPS) == (None, False)
    app, sure = match_application("Wattwurm Hosting <noreply@personio.de>", "Deine Bewerbung", "", APPS)
    assert app["id"] == 3 and not sure  # a display name can be faked: shown, but no status change
    linked = [{"id": 9, "company": "Kranich", "contact_email": "", "link": "https://www.linkedin.com/jobs/view/1"}]
    assert match_application("LinkedIn <news@linkedin.com>", "Neue Jobs für dich", "", linked) == (None, False)


def test_no_match_and_ambiguous():
    assert match_application("a@other.example", "Hallo", "nichts", APPS) == (None, False)
    two = [{"id": 5, "company": "Kranich AG", "position": "Python Entwickler", "contact_email": "jobs@kranich.example", "link": ""},
           {"id": 6, "company": "Kranich AG", "position": "Systemadministrator", "contact_email": "jobs@kranich.example", "link": ""}]
    app, sure = match_application("hr@kranich.example", "Ihre Bewerbung als Systemadministrator", "", two)
    assert app["id"] == 6 and sure
    app, sure = match_application("hr@kranich.example", "Ihre Bewerbung", "Leider nein.", two)
    assert app["id"] in (5, 6) and not sure  # shown, but which of the two is unknown


def test_only_the_address_written_to_counts_as_sure():
    assert match_application("x@mail.leuchtfeuer.example", "Hallo", "", APPS)[1] is False  # domain of the job link
    uk = [{"id": 7, "company": "Tidewater Ltd", "position": "Dev", "contact_email": "jobs@tidewater.co.uk", "link": ""}]
    assert match_application("evil@other.co.uk", "Hi", "", uk) == (None, False)
    assert match_application("hr@mail.tidewater.co.uk", "Hi", "", uk)[1] is True
    free = [{"id": 8, "company": "Klein", "position": "Dev", "contact_email": "chef@posteo.de", "link": "https://www.stellenanzeigen.de/job/1"}]
    assert match_application("fremd@posteo.de", "Absage", "", free) == (None, False)
    assert match_application("noreply@stellenanzeigen.de", "Absage", "", free) == (None, False)
    assert match_application("Chef <CHEF@posteo.de>", "Absage", "", free)[1] is True  # the very same address
    for domain in ("gmx.at", "hotmail.co.uk", "pm.me", "umantis.com"):
        other = [{"id": 9, "company": "Klein", "position": "Dev", "contact_email": f"chef@{domain}", "link": ""}]
        assert match_application(f"fremd@{domain}", "Absage", "", other) == (None, False), domain
    gov = [{"id": 10, "company": "Amt", "position": "Dev", "contact_email": "jobs@amt.gov.uk", "link": ""}]
    assert match_application("x@anderes.gov.uk", "Hi", "", gov) == (None, False)


@pytest.mark.parametrize("expected,subject,text", [

("rejection","Ihre Bewerbung als Systemadministrator","Sehr geehrte Frau Beispiel,\nvielen Dank für Ihr Interesse an unserem Haus. Nach sorgfältiger Prüfung haben wir uns entschieden, den Bewerbungsprozess mit anderen Kandidatinnen und Kandidaten fortzusetzen. Wir wünschen Ihnen alles Gute."),
("rejection","Rückmeldung zu deiner Bewerbung","Hallo Kim,\nleider hat es diesmal nicht geklappt. Die Entscheidung ist uns nicht leicht gefallen, aber wir gehen mit jemand anderem in die nächste Runde."),
("rejection","Your application at Tidewater","Hi Kim,\nThank you for taking the time to interview with us. After careful consideration we will not be moving forward with your candidacy at this time."),
("rejection","Bewerbung Referenz 4711","Guten Tag,\nwir müssen Ihnen leider mitteilen, dass wir Ihre Bewerbung nicht weiter berücksichtigen können."),
("rejection","Ihre Bewerbung","Sehr geehrte Damen und Herren,\nzu unserem Bedauern können wir Ihnen die ausgeschriebene Position nicht anbieten. Ihre Unterlagen löschen wir nach sechs Monaten."),
("rejection","Danke für das Gespräch","Hallo Kim,\ndanke für das nette Gespräch am Dienstag. Wir haben uns intern beraten und möchten den Prozess an dieser Stelle nicht weiterführen."),
("rejection","Update on your application","Dear Kim,\nWhile we were impressed with your background, we have decided to pursue other applicants whose experience more closely matches our needs."),
("interview","Nächste Schritte","Hallo Kim,\ndeine Unterlagen haben uns überzeugt! Hast du nächste Woche Dienstag oder Mittwoch Zeit für ein 30-minütiges Gespräch mit unserem Teamleiter?"),
("interview","Einladung zum persönlichen Gespräch am 14.01.","Sehr geehrte Frau Beispiel,\nwir laden Sie herzlich zu einem persönlichen Gespräch am 14.01. um 10 Uhr in unser Büro ein."),
("interview","Your application – next steps","Hi Kim,\nwe loved your profile and would like to set up a 45 minute video call with our CTO. Please let me know your availability this week."),
("interview","Terminbestätigung","Hallo Kim,\nhiermit bestätige ich unser Interview am 12.01. um 14 Uhr per Teams. Der Link folgt."),
("interview","Bewerbung Python Entwickler","Hallo Frau Beispiel,\nwir würden uns gerne mit Ihnen austauschen. Bitte wählen Sie über folgenden Link einen Termin aus: https://cal.example/x"),
("confirmation","Ihre Bewerbung ist bei uns eingegangen","Guten Tag,\nvielen Dank für Ihre Bewerbung. Wir prüfen Ihre Unterlagen und melden uns in etwa zwei Wochen."),
("confirmation","Danke!","Hallo Kim,\nwir haben deine Unterlagen erhalten. Unser Recruiting-Team schaut sie sich an. Sollten wir dich kennenlernen wollen, melden wir uns für ein Telefoninterview."),
("confirmation","Application received","Hi,\nthanks for applying to Tidewater. Our process: 1. Screening call. 2. Technical interview. 3. Offer. We will be in touch."),
("confirmation","Eingangsbestätigung","Sehr geehrte Frau Beispiel,\nIhre Bewerbung ist eingegangen. So geht es weiter: Zuerst prüfen wir Ihre Unterlagen. Dann führen wir ein Vorstellungsgespräch. Falls Sie zwischenzeitlich eine andere Stelle annehmen, geben Sie uns Bescheid."),
("confirmation","Ihre Bewerbung","Vielen Dank für Ihre Bewerbung. Sollte die Stelle bereits besetzt sein, informieren wir Sie. Bitte haben Sie etwas Geduld."),
("confirmation","Wir haben Ihre Bewerbung erhalten","Guten Tag,\nIhre Bewerbung haben wir erhalten. Bitte sehen Sie von Rückfragen ab. Eine Absage erhalten Sie ebenfalls per Mail."),
("action","Registrierung abschließen","Hallo,\nbitte klicken Sie auf den Link, um Ihre E-Mail-Adresse zu bestätigen und Ihre Bewerbung abzuschicken."),
("action","Fehlende Unterlagen","Guten Tag Frau Beispiel,\nfür die weitere Bearbeitung benötigen wir noch Ihr Arbeitszeugnis. Bitte senden Sie es uns bis Freitag zu."),
("action","Finish your application","Hi Kim,\nyou started an application but did not submit it. Please complete your application within 7 days, otherwise it will be deleted."),
("other","Re: Vorstellungsgespräch am 12.01.","Hallo Frau Beispiel,\nschade, dass Sie den Termin absagen müssen und Ihre Bewerbung zurückziehen. Alles Gute für Sie."),
("other","Abwesenheitsnotiz: Bewerbung Python Entwickler","Ich bin bis 7. Januar nicht im Büro. Ihre Nachricht wird nicht weitergeleitet."),
("other","Re: Unser Vorstellungsgespräch vom Montag","Hallo Frau Beispiel,\nes hat uns gefreut, Sie kennenzulernen. Wir melden uns bis Ende der Woche mit einer Entscheidung."),
("other","Verzögerung im Auswahlverfahren","Guten Tag,\nleider dauert die Auswahl länger als geplant. Wir bitten Sie noch um etwas Geduld und melden uns unaufgefordert."),
])
def test_classify_second_review_round(expected, subject, text):
    assert classify(subject, text) == expected


OWN_LETTER = "Guten Tag,\n\nIhre Anzeige passt zu mir.\n\nÜber eine Einladung zum Gespräch freue ich mich.\n\nKim Beispiel"


@pytest.mark.parametrize("text", [
    "Ich leite das an die Fachabteilung weiter.\n\nAm 23.12.2026 um 10:01 schrieb Kim Beispiel <kim@example.org>:\n"
    + "\n".join("> " + line for line in OWN_LETTER.split("\n")),
    "Ich leite das weiter.\n\nVon: Kim Beispiel <kim@example.org>\nGesendet: Mittwoch, 23. Dezember 2026\n\n" + OWN_LETTER,
    "Ich leite das weiter.\n\n-----Ursprüngliche Nachricht-----\n" + OWN_LETTER,
    "Ihre Nachricht an uns:\n\n" + OWN_LETTER,  # quoted without any mark
])
def test_quoted_own_letter_is_no_invitation(text):
    for body in (text, text.replace("\n", "\r\n")):
        assert classify("AW: Bewerbung als Entwickler", body) == "other"


def test_default_template_never_reads_as_a_reply():
    from bewerbungslotse import letters
    for lang in letters.TEMPLATES:
        body = letters.TEMPLATES[lang][1].format(title="Dev", headline="x", summary="y", salary="", name="Kim", phone="1")
        assert classify("Re: Bewerbung", "Danke.\n\n" + body) == "other", lang


@pytest.mark.parametrize("expected,subject,text", [
    # third review round: none of these may change a status
    ("confirmation", "Bewerbungseingang", "Hiermit bestätigen wir den Eingang Ihrer Bewerbung. Wir haben Ihre Bewerbung erhalten. Der weitere Ablauf: Sichtung der Unterlagen, Telefoninterview, Vorstellungsgespräch vor Ort, Entscheidung."),
    ("confirmation", "We got your application", "Thank you for applying. If there is a match, our recruiter will invite you to an interview within two weeks."),
    ("confirmation", "Ihre Bewerbung", "Vielen Dank für Ihre Bewerbung! Überzeugt uns Ihr Profil, laden wir Sie zu einem Vorstellungsgespräch ein. Andernfalls erhalten Sie eine Absage."),
    ("confirmation", "Application confirmation", "Your application was received. Shortlisted candidates will be asked to book a time for an interview. Other candidates will not be contacted."),
    ("other", "AW: Rückzug meiner Bewerbung", "Schade, dass Sie das Vorstellungsgespräch am Montag nicht wahrnehmen. Wir haben Ihre Bewerbung wie gewünscht zurückgezogen."),
    ("other", "Zwischenstand", "Hallo Kim, wir führen aktuell noch Gespräche mit anderen Kandidaten und melden uns nächste Woche."),
    ("other", "Zwischenbescheid", "Leider können wir Ihnen noch keine Zusage geben. Die Entscheidung fällt im Januar."),
    ("other", "Terminverschiebung", "Leider kann ich den Termin am Montag nicht anbieten. Wir melden uns mit einem neuen Vorschlag."),
    ("confirmation", "Ihre Bewerbung", "Ihre Bewerbung ist eingegangen. Unterlagen, die nicht berücksichtigt werden, löschen wir nach sechs Monaten."),
    ("other", "Absage Messe", "Die Karrieremesse fällt aus. Ihre Bewerbung ist davon nicht betroffen."),
    ("interview", "Einladung", "Vielen Dank für Ihr Interesse, gerne laden wir Sie zu einem Vorstellungsgespräch am 12.01. ein."),
    ("rejection", "Stelle Backend", "Wir haben die Stelle intern besetzt und beenden daher das Verfahren."),
    ("rejection", "Ihre Bewerbung", "Es haben sich viele Personen beworben. Die Wahl ist nicht\nauf Sie gefallen."),
    ("interview", "AW: Bewerbung", "Gerne würden wir Sie zu einem ersten\nGespräch per Teams einladen. Passt Ihnen Montag, 10 Uhr?"),
    ("other", "Terminabsage", "Wegen Krankheit müssen wir das Vorstellungsgespräch am 8. Januar leider absagen. Wir melden uns."),
    ("interview", "Interview invitation", "We were impressed by your CV. Are you available for a 30-minute call with Alex on Tuesday?"),
])
def test_classify_third_review_round(expected, subject, text):
    assert classify(subject, text) == expected
    assert classify(subject, text.replace("\n", "\r\n")) == expected


@pytest.mark.parametrize("expected,text", [

("rejection","vielen Dank für das Gespräch am 12.01. Leider haben wir uns für eine andere Kandidatin entschieden."),
("rejection","vielen Dank für den Termin zum Vorstellungsgespräch am 12.01. Leider haben wir uns für eine andere Kandidatin entschieden."),
("rejection","vielen Dank für den Termin am 12.01. Leider haben wir uns für eine andere Kandidatin entschieden."),
("rejection","vielen Dank, dass Sie zum Vorstellungsgespräch bei uns waren, der Termin war am 12.01.2026. Leider haben wir uns für eine andere Kandidatin entschieden."),
("rejection","wir beziehen uns auf unser Interview am 12.01.2026. Leider haben wir uns für andere Kandidaten entschieden."),
("rejection","Ihre Bewerbung vom 3.12.2026. Leider können wir Sie nicht berücksichtigen."),
("rejection","Sie waren zum Vorstellungsgespräch am 8.1. Uns hat der Termin gefallen. Leider haben wir uns für andere Kandidaten entschieden."),
("rejection","danke für deinen Termin zum Kennenlerngespräch am 12.01. Wir haben uns für eine andere Person entschieden."),
("rejection","Your appointment for the interview was on 12.01. Unfortunately we decided to proceed with other candidates."),
("rejection","Thank you for coming to the interview appointment on January 8. Unfortunately, we will not be moving forward."),
("rejection","Thank you for choosing a slot for an interview with us on January 8. Unfortunately, we will not be moving forward."),
("interview","vielen Dank für Ihre Bewerbung vom 8. Januar. Wir laden Sie zu einem Vorstellungsgespräch ein."),
("interview","vielen Dank für Ihre Bewerbung vom 12.01. Wir laden Sie zu einem Vorstellungsgespräch ein."),
("interview","nach dem Eingang Ihrer Bewerbung am 12.01. Wir laden Sie zu einem Vorstellungsgespräch ein."),
("interview","Wir laden Sie zu einem Vorstellungsgespräch ein am 12.01. Falls der Termin nicht passt, melden Sie sich."),
("other","Leider ist unser Büro geschlossen bis 6.1. Nicht dringende Anfragen beantworten wir danach, einen Parkplatz können wir nicht anbieten."),
("other","Leider sind wir nicht erreichbar bis 12.01. Danach können wir Ihnen gern einen Rückruf anbieten."),
("confirmation","vielen Dank für Ihre Bewerbung. Leider kann ich vor dem 12.01. Nichts Neues sagen, eine Zusage gibt es nicht vorher."),
("other","die Stelle Nr. 5. Bitte beachten Sie den Ablauf."),
])
def test_dates_do_not_glue_sentences_together(expected, text):
    for body in ("Guten Tag,\n\n" + text, "Guten Tag,\r\n\r\n" + text):
        assert classify("Ihre Bewerbung", body) == expected


def test_hard_wrapped_mail_is_read_as_sentences():
    wrapped = "Guten Tag,\r\nwir haben uns leider für eine\r\nandere Kandidatin entschieden."
    assert classify("Ihre Bewerbung", wrapped) == "rejection"
    assert classify("Danke", "vielen Dank für Ihre Bewerbung\r\n\r\nWir laden Sie zu einem Vorstellungsgespräch am 12.01. ein.") == "interview"
    assert classify("Ihre Bewerbung", "Guten Tag,\nwir haben uns leider für eine\nandere Kandidatin entschieden.") == "rejection"
    assert classify("Ihre Bewerbung", "Bei Eignung laden wir Sie\nzu einem Vorstellungsgespräch ein.") == "other"


def test_status_changes_never_go_backwards():
    assert new_status("confirmation", "applied") == "confirmed"
    assert new_status("confirmation", "interview") is None
    assert new_status("rejection", "interview") == "rejected"
    assert new_status("interview", "rejected") == "interview"
    assert new_status("action", "applied") is None
    assert new_status("rejection", "offer") is None
