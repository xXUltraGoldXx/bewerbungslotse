# Bewerbungslotse

**English** · [Deutsch](README.de.md)

A self-hosted assistant for your own job search. It collects job ads from public sources, rates how well
each one fits you, drafts the cover letter, sends it through your own mail account when you click, reads
the replies and keeps the tracker up to date. Everything runs on your machine and is configured in the
browser.

[![CI](https://github.com/xXUltraGoldXx/bewerbungslotse/actions/workflows/ci.yml/badge.svg)](https://github.com/xXUltraGoldXx/bewerbungslotse/actions/workflows/ci.yml)

![Job list with fit rating](docs/screenshots/stellen.png)

## What it does

- **Search** in sources that need no account: the job board of the German Federal Employment Agency
  (Bundesagentur für Arbeit), Arbeitnow, Personio career pages of companies you name, and any RSS/Atom feed.
- **Paste an ad by hand** from a portal the search does not query: it is rated like the others and you can
  draft the letter. The link is stored, never fetched.
- **Fit 1–5** for every ad from your own rules: required and nice-to-have keywords, remote wish, minimum
  salary, excluded title words and companies. An AI provider can refine the rating. This is optional and
  works with OpenAI-compatible servers (including local ones such as Ollama or LM Studio) and Anthropic.
- **Cover letter draft** from a template or from the AI. Nothing is sent before you press "Send now" (or the
  matching button in your Telegram chat).
  Self-sending above a fit threshold exists, is off by default and has a daily cap.
- **Inbox**: reads your mailbox over IMAP (read-only) and recognises receipt, rejection, interview
  invitation and "action needed" mails. The tracker status follows.
- **Tracker** with history, search and filter, answer and invitation rate, CSV and Excel export, CSV import
  (bring the spreadsheet you kept so far), appointments as ICS.
- **Follow-up reminders**: applications without an answer show up on the overview after 14 days (adjustable).
- **CV** as a print view built from your profile.
- **Telegram bot** (optional) for notifications and three buttons: draft, send, dismiss.
- Interface in German and English.

| Tracker | Settings |
| --- | --- |
| ![Tracker](docs/screenshots/tracker.png) | ![Settings](docs/screenshots/einstellungen.png) |

## What it deliberately does not do

- It does not log in to job portals and does not fill in their forms. No scraping of LinkedIn, StepStone,
  Indeed or similar sites: their terms forbid it and captchas break it. For such jobs use the button
  "Add to tracker (applied myself)".
- It does not invent facts for your cover letter. The AI is told to use only what your profile says. It
  receives the job ad, your profile and your search criteria; read every draft anyway.

## Install

### Docker

```bash
git clone https://github.com/xXUltraGoldXx/bewerbungslotse.git
cd bewerbungslotse
docker compose up -d
```

Open <http://127.0.0.1:8484> and set a password. The port is published on localhost only; data lives in the
Docker volume `lotse-data`. If you prefer a folder on the host (`./data:/data`), give it to the container
user first: `chown 10001 data`.

### Python (3.11 or newer)

```bash
uv tool install git+https://github.com/xXUltraGoldXx/bewerbungslotse.git
# or: pipx install git+https://github.com/xXUltraGoldXx/bewerbungslotse.git
bewerbungslotse
```

From a release download: `pip install bewerbungslotse-0.2.0-py3-none-any.whl`.

For Anthropic as AI provider the `anthropic` package has to be in the same environment:
`uv tool install --with anthropic git+https://github.com/xXUltraGoldXx/bewerbungslotse.git`
(pipx: `pipx inject bewerbungslotse anthropic`). The Docker image does not include it.

### Try it with example data

```bash
bewerbungslotse --data ./demo-data demo
bewerbungslotse --data ./demo-data serve
```

## First steps

1. **Settings → Profile**: name, a one-sentence headline, experience.
2. **Settings → Search**: search terms, required keywords, exclusions, salary.
3. **Overview → Run search**. New jobs appear under *Jobs*, best fit first.
4. Optional: **Mail account** (SMTP to send, IMAP to read replies), **Documents** (PDFs that get attached),
   **AI**, **Telegram**, **Automation** (daily search time, inbox interval, self-sending).

## Commands

| Command | Purpose |
| --- | --- |
| `bewerbungslotse` / `bewerbungslotse serve` | start the web interface (`--host`, `--port`) |
| `bewerbungslotse search` / `inbox` | run once, e.g. from cron |
| `bewerbungslotse set-password` | set or reset the password (asks for it, or reads `BL_PASSWORD`) |
| `bewerbungslotse demo` | fill an empty database with example data |
| `bewerbungslotse genkey` | print a key for `BL_SECRET_KEY` |

| Variable | Default | Meaning |
| --- | --- | --- |
| `BL_DATA_DIR` | `~/.local/share/bewerbungslotse` | database, key file, uploaded PDFs |
| `BL_HOST` / `BL_PORT` | `127.0.0.1` / `8484` | listen address |
| `BL_SECRET_KEY` | key file in the data folder | encryption key for stored credentials |
| `BL_HTTPS` | `0` | `1` marks the session cookie as Secure (behind a TLS proxy) |
| `BL_ALLOWED_HOSTS` | empty | extra host names the interface answers to, comma separated; requests for other names get a 400 |

### Reaching it from another machine

Out of the box the interface answers on `127.0.0.1`/`localhost` only. To use it over a network: set the
password first (`bewerbungslotse set-password`), put a reverse proxy with TLS in front, set `BL_HTTPS=1` and
add the host name to `BL_ALLOWED_HOSTS`. Until a password exists, whoever opens the page first sets it.

## Self-sending

Off by default. When you switch it on, the application writes to companies without asking, so the gates are
narrow on purpose: only jobs found in the same search run are considered, the rule rating alone must reach your threshold (an AI rating never unlocks sending), the
ad must name exactly one mail address, that address, its domain and that company must be new (drafts already
sent and the contact addresses in your tracker count; on free mail and platform domains only the address counts), the letter comes from the template, and at most 10
mails go out per day whatever you configure. Job ads are text from strangers; an
ad written to pass your rules still receives your name, phone number, letter and attached PDFs. Leave it off
if that worries you.

The daily search starts once the configured time has passed; after a restart later that day it catches up.
If you enter a time that is already over, the search starts within a minute.

## Replies in the mailbox

Recognition works with word patterns in German and English. It is an estimate: unusual wording ends up as
"Reply", and now and then a mail is read wrongly. Every recognised mail is listed in the history of its
application, so a wrong status is one click to correct, and the setting "Change the status from recognised
replies" switches the automatic change off altogether. Quoted text below a reply is ignored.

A reply changes a status by itself only when the sender's domain is the one the application was mailed to
(the contact address in the tracker). On shared domains (free mail, application platforms) the address has
to be exactly the same. Mails that merely name the company, or come from a portal or a free
mail provider, show up in the history with a note and leave the status alone. Sender addresses can be forged;
the application does not verify DKIM or SPF, your mail provider does. Mails older than the application are
ignored. Up to 200 mails of the last 14 days are looked at per run; mails that belong to no application are
read again on every run and never stored.

## Known limits

- Error messages, history entries and the log are German, also with the English interface.
- A job you already mailed cannot be mailed a second time from the application (for example after a bounce).
  Write that one mail from your mail program.
- The Telegram button "Senden" sends the current version of that draft, also if you changed it in the
  interface after the chat message. Whoever controls the configured chat can press it.
- After a broken connection the application cannot tell whether a mail went out and asks you. It does not
  put a copy into your sent folder; whether one appears there depends on your mail provider.
- Redirects from job sources to addresses inside your network are refused when the target is written as an
  address or as localhost. A public name that points inward is not detected.

## How the rule rating works

Required keyword in the title +3, in the text +1. Nice-to-have keywords +2/+1, capped at 4 in total.
Remote wish, salary and location add or remove points. 1, 4, 7 and 10 points lead to fit 2, 3, 4
and 5. Without any required keyword the fit stays at 2 or lower. The job page lists every point.

## Data and privacy

Everything is stored in one SQLite file in the data folder. Credentials are encrypted; see
[SECURITY.md](SECURITY.md) for details and limits. The application contacts only the job sources you
enable, your mail server, and the AI provider and Telegram if you configure them.

The public interfaces of the job sources belong to their operators. Keep the search interval reasonable
(once or twice a day) and respect their terms.

## Development

```bash
uv sync --extra dev
uv run pytest
```

Tests run without network access.

## License

[AGPL-3.0-or-later](LICENSE)
