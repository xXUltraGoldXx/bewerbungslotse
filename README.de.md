# Bewerbungslotse

[English](README.md) · **Deutsch**

Ein Werkzeug für die eigene Jobsuche, das auf dem eigenen Rechner läuft. Es sammelt Stellenanzeigen aus
frei zugänglichen Quellen, bewertet, wie gut jede Stelle passt, entwirft das Anschreiben, verschickt es
nach einem Klick über das eigene Mailkonto, liest die Antworten und führt den Tracker nach. Eingestellt
wird alles im Browser.

![Stellenliste mit Fit-Bewertung](docs/screenshots/stellen.png)

## Was es kann

- **Suche** in Quellen ohne Konto: Jobbörse der Bundesagentur für Arbeit, Arbeitnow, Personio-Karriereseiten
  frei wählbarer Firmen und beliebige RSS-/Atom-Feeds.
- **Anzeige von Hand einfügen**, etwa aus einem Portal, das die Suche nicht abfragt: sie wird wie die anderen
  bewertet, und das Anschreiben lässt sich entwerfen. Der Link wird gespeichert, nie abgerufen.
- **Fit 1–5** je Anzeige nach eigenen Regeln: Pflicht- und Wunsch-Stichwörter, Homeoffice-Wunsch,
  Gehalts-Untergrenze, Ausschlüsse für Titel und Firmen. Eine KI kann die Bewertung verfeinern. Das ist
  freiwillig und geht mit OpenAI-kompatiblen Servern (auch lokal, z. B. Ollama oder LM Studio) und Anthropic.
- **Anschreiben-Entwurf** aus Vorlage oder KI. Verschickt wird erst nach dem Klick auf „Jetzt senden“.
  Selbstversand ab einer Fit-Schwelle gibt es, er ist ab Werk aus und hat eine Tagesgrenze.
- **Postfach**: liest das Mailkonto per IMAP (nur lesend) und erkennt Eingangsbestätigung, Absage, Einladung
  und Mails, bei denen noch etwas zu tun ist. Der Status im Tracker zieht nach.
- **Tracker** mit Verlauf, Suche und Filter, Antwort- und Einladungsquote, Export als CSV und Excel,
  CSV-Import (die bisherige Tabelle mitbringen), Termine als ICS.
- **Nachfass-Erinnerung**: Bewerbungen ohne Antwort stehen nach 14 Tagen (einstellbar) auf der Übersicht.
- **Lebenslauf** als Druckansicht aus den Profildaten.
- **Telegram-Bot** (freiwillig) für Meldungen und drei Knöpfe: Entwurf, Senden, Verwerfen.
- Oberfläche auf Deutsch und Englisch.

| Tracker | Einstellungen |
| --- | --- |
| ![Tracker](docs/screenshots/tracker.png) | ![Einstellungen](docs/screenshots/einstellungen.png) |

## Was es bewusst nicht tut

- Es meldet sich nicht bei Jobportalen an und füllt keine fremden Formulare aus. Kein Auslesen von LinkedIn,
  StepStone, Indeed und ähnlichen Seiten: deren Bedingungen verbieten das, und Captchas machen es
  unzuverlässig. Für solche Stellen gibt es den Knopf „In den Tracker (selbst beworben)“.
- Es erfindet nichts für das Anschreiben. Die KI soll nur verwenden, was im Profil steht. Sie bekommt die Anzeige,
  das Profil und die Suchkriterien; jeden Entwurf trotzdem lesen.

## Installation

### Docker

```bash
git clone https://github.com/xXUltraGoldXx/bewerbungslotse.git
cd bewerbungslotse
docker compose up -d
```

Dann <http://127.0.0.1:8484> öffnen und ein Passwort festlegen. Der Port ist nur auf dem eigenen Rechner
erreichbar; die Daten liegen im Docker-Volume `lotse-data`. Wer lieber einen Ordner auf dem Rechner nimmt
(`./data:/data`), übergibt ihn vorher dem Nutzer im Container: `chown 10001 data`.

### Python (ab 3.11)

```bash
uv tool install git+https://github.com/xXUltraGoldXx/bewerbungslotse.git
# oder: pipx install git+https://github.com/xXUltraGoldXx/bewerbungslotse.git
bewerbungslotse
```

Aus dem Release-Download: `pip install bewerbungslotse-0.2.0-py3-none-any.whl`.

Für Anthropic als KI-Anbieter muss das Paket `anthropic` in derselben Umgebung liegen:
`uv tool install --with anthropic git+https://github.com/xXUltraGoldXx/bewerbungslotse.git`
(pipx: `pipx inject bewerbungslotse anthropic`). Im Docker-Image ist es nicht enthalten.

### Mit Beispieldaten ausprobieren

```bash
bewerbungslotse --data ./demo-daten demo
bewerbungslotse --data ./demo-daten serve
```

## Erste Schritte

1. **Einstellungen → Profil**: Name, Kurzprofil in einem Satz, Berufserfahrung.
2. **Einstellungen → Suche**: Suchbegriffe, Pflicht-Stichwörter, Ausschlüsse, Gehalt.
3. **Übersicht → Suche starten**. Neue Stellen stehen unter *Stellen*, die passendsten oben.
4. Bei Bedarf: **Mailkonto** (SMTP zum Senden, IMAP zum Lesen der Antworten), **Unterlagen** (PDFs für den
   Anhang), **KI**, **Telegram**, **Automatik** (Uhrzeit der täglichen Suche, Postfach-Takt, Selbstversand).

## Befehle

| Befehl | Zweck |
| --- | --- |
| `bewerbungslotse` / `bewerbungslotse serve` | Oberfläche starten (`--host`, `--port`) |
| `bewerbungslotse search` / `inbox` | einmal ausführen, z. B. per Cron |
| `bewerbungslotse set-password` | Passwort setzen oder zurücksetzen (fragt nach oder liest `BL_PASSWORD`) |
| `bewerbungslotse demo` | leere Datenbank mit Beispieldaten füllen |
| `bewerbungslotse genkey` | Schlüssel für `BL_SECRET_KEY` ausgeben |

| Variable | Vorgabe | Bedeutung |
| --- | --- | --- |
| `BL_DATA_DIR` | `~/.local/share/bewerbungslotse` | Datenbank, Schlüsseldatei, hochgeladene PDFs |
| `BL_HOST` / `BL_PORT` | `127.0.0.1` / `8484` | Adresse, auf der der Server lauscht |
| `BL_SECRET_KEY` | Schlüsseldatei im Datenordner | Schlüssel für gespeicherte Zugangsdaten |
| `BL_HTTPS` | `0` | `1` setzt das Sitzungs-Cookie auf Secure (hinter einem TLS-Proxy) |
| `BL_ALLOWED_HOSTS` | leer | weitere Hostnamen, unter denen die Oberfläche antwortet, mit Komma getrennt; andere Namen bekommen 400 |

### Von einem anderen Rechner erreichen

Ab Werk antwortet die Oberfläche nur unter `127.0.0.1`/`localhost`. Für den Zugriff übers Netz: zuerst das
Passwort setzen (`bewerbungslotse set-password`), einen Reverse-Proxy mit TLS davorschalten, `BL_HTTPS=1`
setzen und den Hostnamen in `BL_ALLOWED_HOSTS` eintragen. Solange kein Passwort existiert, legt es fest, wer
die Seite zuerst öffnet.

## Selbstversand

Ab Werk aus. Eingeschaltet schreibt das Programm Firmen ohne Rückfrage an, deshalb sind die Schranken
absichtlich eng: Es zählen nur Stellen aus demselben Suchlauf, die Regel-Bewertung allein muss die Schwelle erreichen (eine KI-Bewertung schaltet den
Versand nie frei), die Anzeige muss genau eine Mailadresse nennen, Adresse, deren Domain und Firma müssen neu
sein (es zählen verschickte Entwürfe und die Kontaktadressen im Tracker; bei Freemailern und Plattform-Domains
zählt nur die Adresse), das Anschreiben kommt aus der Vorlage, und es gehen höchstens 10 Mails am Tag raus, egal was eingestellt ist.
Anzeigen sind Texte von Fremden; eine Anzeige, die auf die eigenen Regeln zugeschnitten ist, bekommt trotzdem
Name, Telefonnummer, Anschreiben und die angehängten PDFs. Wem das nicht geheuer ist, lässt es aus.

Die tägliche Suche startet, sobald die eingestellte Uhrzeit vorbei ist; nach einem Neustart später am Tag
wird sie nachgeholt. Wer eine Uhrzeit einträgt, die schon vorbei ist, startet die Suche binnen einer Minute.

## Antworten im Postfach

Die Erkennung arbeitet mit Wortmustern auf Deutsch und Englisch. Sie ist eine Schätzung: Ungewohnte
Formulierungen landen als „Antwort“, und hin und wieder wird eine Mail falsch gelesen. Jede erkannte Mail steht
im Verlauf ihrer Bewerbung, ein falscher Status ist also mit einem Klick korrigiert, und die Einstellung
„Status aus erkannten Antworten selbst ändern“ schaltet die Automatik ganz ab. Zitierter Text unter einer
Antwort wird nicht gewertet.

Eine Antwort ändert den Status nur dann von selbst, wenn die Absender-Domain die ist, an die die Bewerbung
ging (Kontaktadresse im Tracker). Bei geteilten Domains (Freemailer, Bewerbungsplattformen) muss die Adresse
genau dieselbe sein. Mails, die die Firma nur nennen oder von einem Portal oder Freemailer
kommen, stehen mit Hinweis im Verlauf und lassen den Status in Ruhe. Absenderadressen lassen sich fälschen;
DKIM und SPF prüft der Mailanbieter, nicht dieses Programm. Mails, die älter sind als die Bewerbung, werden
übergangen. Je Lauf werden bis zu 200 Mails der letzten 14 Tage angesehen; Mails, die zu keiner Bewerbung
gehören, werden bei jedem Lauf neu gelesen und nie gespeichert.

## Bekannte Grenzen

- Fehlermeldungen, Verlaufseinträge und das Protokoll sind deutsch, auch bei englischer Oberfläche.
- Eine Stelle, die schon angeschrieben wurde, lässt sich aus dem Programm kein zweites Mal anschreiben (etwa
  nach einem Rückläufer). Diese eine Mail geht aus dem eigenen Mailprogramm.
- Der Telegram-Knopf „Senden“ verschickt die aktuelle Fassung des Entwurfs, auch wenn er nach der
  Chat-Nachricht in der Oberfläche geändert wurde. Wer den eingetragenen Chat kontrolliert, kann ihn drücken.
- Nach einem Verbindungsabbruch weiß das Programm nicht, ob eine Mail rausging, und fragt nach. Es legt keine
  Kopie unter „Gesendet“ ab; ob dort eine erscheint, hängt vom Mailanbieter ab.
- Umleitungen von Stellen-Quellen auf Adressen im eigenen Netz werden abgelehnt, wenn das Ziel als Adresse
  oder als localhost geschrieben ist. Ein öffentlicher Name, der nach innen zeigt, wird nicht erkannt.

## So rechnet die Regel-Bewertung

Pflicht-Stichwort im Titel +3, im Text +1. Wunsch-Stichwörter +2/+1, zusammen höchstens 4. Homeoffice-Wunsch,
Gehalt und Ort geben oder nehmen Punkte. Ab 1, 4, 7 und 10 Punkten gibt es Fit 2, 3, 4 und 5. Ohne
ein Pflicht-Stichwort bleibt es bei höchstens Fit 2. Auf der Seite der Stelle steht jeder Punkt einzeln.

## Daten und Datenschutz

Alles liegt in einer SQLite-Datei im Datenordner. Zugangsdaten sind verschlüsselt; Einzelheiten und Grenzen
stehen in [SECURITY.md](SECURITY.md). Das Programm spricht nur mit den eingeschalteten Stellen-Quellen, dem
eigenen Mailserver und, falls eingerichtet, mit dem KI-Anbieter und Telegram.

Die öffentlichen Schnittstellen der Stellen-Quellen gehören ihren Betreibern. Die Suche ein- bis zweimal am
Tag reicht; deren Bedingungen gelten.

## Entwicklung

```bash
uv sync --extra dev
uv run pytest
```

Die Tests laufen ohne Netzzugriff.

## Lizenz

[AGPL-3.0-or-later](LICENSE)
