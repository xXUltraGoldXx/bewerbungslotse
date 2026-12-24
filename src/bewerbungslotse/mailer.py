"""SMTP sending and read-only IMAP access with the user's own mail account."""
import datetime as dt
import email
import email.utils
import email.policy
import imaplib
import smtplib
import ssl
import zlib
from email.header import decode_header, make_header
from email.message import EmailMessage
from pathlib import Path

from .sources import plain, _clean


class MailError(Exception):
    pass


class MailUnclear(MailError):
    """The connection broke while the message was being handed over: it may or may not have gone out."""


def build(sender: str, name: str, to_addr: str, subject: str, body: str, attachments: list) -> EmailMessage:
    """attachments: list of (display name, path). EmailMessage rejects line breaks in headers."""
    msg = EmailMessage()
    msg["From"] = email.utils.formataddr((name, sender))
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=sender.rsplit("@", 1)[-1] or None)
    msg.set_content(body)
    for shown, path in attachments:
        msg.add_attachment(Path(path).read_bytes(), maintype="application", subtype="pdf", filename=shown)
    return msg


def smtp_settings(store) -> dict:
    return {"host": store.get("mail.smtp_host"), "port": store.num("mail.smtp_port", 465),
            "security": store.get("mail.smtp_security"), "user": store.get("mail.smtp_user"),
            "password": store.get("mail.smtp_password"),
            "sender": store.get("mail.from") or store.get("mail.smtp_user")}


def _smtp(cfg: dict, smtp_ssl=smtplib.SMTP_SSL, smtp_plain=smtplib.SMTP):
    if not cfg["host"] or not cfg["sender"]:
        raise MailError("SMTP ist nicht eingerichtet")
    context = ssl.create_default_context()
    if cfg["security"] == "ssl":
        conn = smtp_ssl(cfg["host"], cfg["port"], timeout=30, context=context)
    else:
        conn = smtp_plain(cfg["host"], cfg["port"], timeout=30)
        # No silent fallback to an unencrypted connection: the password would go out in clear text.
        conn.starttls(context=context)
    if cfg["user"]:
        conn.login(cfg["user"], cfg["password"])
    return conn


def _connect(cfg: dict, **classes):
    try:
        return _smtp(cfg, **classes)
    except MailError:
        raise
    except Exception as e:  # noqa: BLE001 - also encoding errors from odd passwords; the text must not quote them
        raise MailError(f"Verbindung zum Mailserver fehlgeschlagen ({type(e).__name__})") from None


def send(cfg: dict, msg: EmailMessage, **classes) -> None:
    conn = _connect(cfg, **classes)
    try:
        conn.send_message(msg)
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError,
            smtplib.SMTPNotSupportedError, ValueError) as e:
        raise MailError(f"Mailserver hat die Nachricht abgelehnt ({type(e).__name__})") from None
    except Exception as e:  # noqa: BLE001
        raise MailUnclear(f"Verbindung beim Senden abgebrochen ({type(e).__name__}). "
                          "Bitte im Postausgang prüfen, ob die Mail verschickt wurde.") from None
    try:
        conn.quit()
    except Exception:  # noqa: BLE001 - the server already accepted the message
        pass


def test_smtp(cfg: dict, **classes) -> None:
    conn = _connect(cfg, **classes)
    try:
        conn.quit()
    except Exception:  # noqa: BLE001
        pass


def imap_settings(store) -> dict:
    return {"host": store.get("mail.imap_host"), "port": store.num("mail.imap_port", 993),
            "user": store.get("mail.imap_user") or store.get("mail.smtp_user"),
            "password": store.get("mail.imap_password") or store.get("mail.smtp_password"),
            "folder": store.get("mail.imap_folder") or "INBOX"}


def _header(value) -> str:
    try:
        return _clean(make_header(decode_header(str(value or ""))))[:500]
    except Exception:  # noqa: BLE001 - broken encodings in the wild
        return _clean(value)[:500]


def body_text(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html")) if hasattr(msg, "get_body") else None
    if part is None:
        return ""
    try:
        content = part.get_content()
    except Exception:  # noqa: BLE001
        return ""
    return plain(content) if part.get_content_type() == "text/html" else str(content)[:20000]


def read_inbox(cfg: dict, days: int = 14, limit: int = 200, imap_class=imaplib.IMAP4_SSL, known=frozenset(),
               skipped: list | None = None) -> list:
    """Newest mails as dicts. The folder is opened read-only: nothing is moved, flagged or deleted.
    Mails whose Message-ID is in `known` are not downloaded again."""
    if not cfg["host"] or not cfg["user"]:
        raise MailError("IMAP ist nicht eingerichtet")
    out = []
    try:
        conn = imap_class(cfg["host"], cfg["port"], ssl_context=ssl.create_default_context(), timeout=30)
        try:
            conn.login(cfg["user"], cfg["password"])
            folder = cfg["folder"].replace("\\", "").replace('"', "")
            if conn.select(f'"{folder}"', readonly=True)[0] != "OK":
                raise MailError("IMAP-Ordner nicht gefunden")
            since = (dt.date.today() - dt.timedelta(days=days)).strftime("%d-%b-%Y")
            typ, found = conn.search(None, "SINCE", since)
            if typ != "OK":
                raise MailError("Postfach nicht lesbar (Suche abgelehnt)")
            for num in (found[0] or b"").split()[-limit:]:
                try:
                    typ, head = conn.fetch(num, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
                    if typ != "OK":
                        raise ValueError("fetch refused")
                    head = next((p[1] for p in head if isinstance(p, tuple)), b"")
                    if _clean(email.message_from_bytes(head)["Message-ID"]).strip()[:300] in known:
                        continue
                    data = conn.fetch(num, "(BODY.PEEK[])")[1]
                    raw = next((p[1] for p in data if isinstance(p, tuple)), None)
                    if not raw:
                        raise ValueError("no content")
                    msg = email.message_from_bytes(raw, policy=email.policy.default)
                    fields = {k: _header(msg.get(k)) for k in ("Message-ID", "From", "Subject", "Date")}
                    text = _clean(body_text(msg)).replace("\r\n", "\n").replace("\r", "\n")
                    fallback = "|".join(fields.values()) + f"|{zlib.crc32(text.encode()):08x}"
                    out.append({"msgid": (fields["Message-ID"].strip() or fallback)[:300],
                                "from": fields["From"], "subject": fields["Subject"], "date": fields["Date"][:40],
                                "text": text})
                except (OSError, imaplib.IMAP4.abort):
                    raise
                except Exception:  # noqa: BLE001 - any stranger can send a malformed mail: skip it, read the rest
                    if skipped is not None:
                        skipped.append(num)
                    continue
        finally:
            try:
                conn.logout()
            except Exception:  # noqa: BLE001
                pass
    except MailError:
        raise
    except Exception as e:  # noqa: BLE001 - server texts can quote the login, so only the type is shown
        raise MailError(f"Postfach nicht lesbar ({type(e).__name__})") from None
    return out
