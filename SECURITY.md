# Security

Please report vulnerabilities through GitHub's private vulnerability reporting on this repository
("Security" tab, "Report a vulnerability"), not in a public issue.

## What the application does to protect your data

- The interface has one account. The password is stored as a salted hash (scrypt via Werkzeug).
- Mail passwords, the AI key and the Telegram token are encrypted with Fernet (AES-128-CBC + HMAC) before
  they are written to the database. The interface never shows them again.
- Every form carries a CSRF token; the session cookie is HttpOnly and SameSite=Strict.
- The server listens on 127.0.0.1 unless you tell it otherwise. The Docker setup publishes the port on
  localhost only. Requests for host names other than localhost are refused unless listed in
  `BL_ALLOWED_HOSTS`.
- Five wrong passwords from one address lock the login for that address for five minutes.
- The mailbox is opened read-only. Only mails matched to an application in the tracker are stored (sender,
  subject, first 300 characters). A mail changes a status only if its sender domain is the one the application was mailed to.
  Sender addresses can be forged; DKIM and SPF are your mail provider's job.
- Texts from job sources are stored as plain text and never rendered as HTML.
- Error messages in the log name the kind of error only, because library messages can quote addresses and
  tokens.

## Limits you should know

- With the default setup the encryption key (`secret.key`) lies next to the database. Somebody who can read
  the whole data folder can decrypt the stored credentials. Set `BL_SECRET_KEY` to keep the key elsewhere.
- There is no TLS built in. To reach the interface from another machine, put a reverse proxy with TLS in
  front and set `BL_HTTPS=1`.
- With an AI provider on the internet, job ads, your profile text, your search criteria and the salary
  sentence are sent to that provider. Job ads can
  contain text aimed at the AI. Its rating is shown but never triggers a mail, and drafts wait for your click.
- Self-sending (off by default) writes to addresses found in job ads. See the README for its gates and the
  remaining risk.
- Behind a reverse proxy all visitors share one address, so the login lock applies to everybody at once.
- Until the first password is set, whoever opens the page first sets it. Use `bewerbungslotse set-password`
  before exposing the interface to a network.
