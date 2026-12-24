"""Job sources that work without an account: public APIs and feeds only.

Every source returns a list of dicts with the keys in JOB_KEYS. Network access goes through the
`fetch` argument so tests can run offline.
"""
import base64
import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import time
import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

from . import USER_AGENT

JOB_KEYS = ("source", "company", "title", "url", "location", "posted", "salary", "text", "email", "remote")
BA_KEY = "jobboerse-jobsuche"  # public client id documented for the job search of the Bundesagentur für Arbeit
MAX_BYTES = 8_000_000


def _internal(host: str) -> bool:
    # ponytail: literal addresses and "localhost" only; a public name that resolves to an internal address
    # still gets through. Pin the resolved address if this ever runs on a shared network.
    host = host.lower().rstrip(".")
    if host in ("localhost", "") or host.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        return not ipaddress.ip_address(host.strip("[]")).is_global
    except ValueError:
        pass
    try:  # "127.1" and "2130706433" are addresses too
        return not ipaddress.ip_address(socket.inet_aton(host)).is_global
    except OSError:
        return False


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to http(s), and never carry an API key to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urlparse(newurl)
        if target.scheme not in ("http", "https") or _internal(target.hostname or ""):
            raise urllib.error.HTTPError(newurl, code, "redirect refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and target.hostname != urllib.parse.urlparse(req.full_url).hostname:
            new.headers = {k: v for k, v in new.headers.items() if k.lower() == "user-agent"}
        return new


_opener = urllib.request.build_opener(_Redirects)


def fetch(url: str, headers: dict | None = None, timeout: int = 25) -> str:
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise ValueError("only http(s) URLs")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with _opener.open(req, timeout=timeout) as r:
        return r.read(MAX_BYTES).decode("utf-8", "replace")


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("br", "p", "li", "div", "h1", "h2", "h3", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(markup: str) -> str:
    """Job texts are stored as plain text, so nothing from a source is ever rendered as HTML."""
    p = _Text()
    p.feed(html.unescape(markup or "") if "&lt;" in (markup or "") else (markup or ""))
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n\s*", "\n\n", text).strip()[:20000]


def all_emails(text: str) -> list:
    found = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text or "")
    return list(dict.fromkeys(m.lower() for m in found if not m.lower().endswith((".png", ".jpg", ".gif", ".svg"))))


def emails_in(text: str) -> str:
    found = all_emails(text)
    return found[0] if found else ""


def _clean(value) -> str:
    # Control characters and lone surrogates from a source would break the database write or the Excel export.
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", "", str(value if value is not None else ""))


def http_url(url) -> str:
    try:
        return url if urllib.parse.urlparse(url or "").scheme in ("http", "https") else ""
    except (ValueError, TypeError, AttributeError):  # "https://[x" is no URL
        return ""


def uid(url: str, company: str = "", title: str = "") -> str:
    return hashlib.sha256((url or f"{company}|{title}").strip().lower().encode()).hexdigest()[:20]


def _job(**kw) -> dict:
    job = {k: "" for k in JOB_KEYS}
    job["remote"] = 0
    job.update(kw)
    job["text"] = _clean(plain(_clean(job["text"])))
    job["email"] = job["email"] or emails_in(job["text"])
    for k in ("company", "title", "location", "salary"):
        job[k] = re.sub(r"\s+", " ", _clean(job[k])).strip()[:200]
    for k in ("source", "url", "posted", "email"):
        job[k] = _clean(job[k]).strip()[:500]
    job["url"] = http_url(job["url"])
    return job


def _matches(keywords: list, text: str) -> bool:
    low = text.lower()
    return not keywords or any(k.lower() in low for k in keywords)


def _since(days: int) -> dt.date:
    return dt.date.today() - dt.timedelta(days=days)


# ---------------------------------------------------------------- Bundesagentur für Arbeit
def arbeitsagentur(keywords: list, location: str = "", radius: int = 40, days: int = 7, fetch=fetch,
                   max_details: int = 60, pause: float = 0.3, errors: list | None = None) -> list:
    base = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc"
    head = {"X-API-Key": BA_KEY}
    seen = {}
    for word in keywords[:15]:
        params = {"was": word, "angebotsart": 1, "veroeffentlichtseit": days, "size": 50,
                  "pav": "false", "zeitarbeit": "false"}
        if location:
            params.update(wo=location, umkreis=radius)
        try:
            data = json.loads(fetch(f"{base}/v6/jobs?{urllib.parse.urlencode(params)}", head))
        except Exception as e:  # noqa: BLE001 - one failing search term must not drop the others
            if errors is not None:
                errors.append(f"Arbeitsagentur „{word}“: {type(e).__name__}")
            continue
        found = data.get("ergebnisliste") or data.get("stellenangebote") or [] if isinstance(data, dict) else []
        for j in found if isinstance(found, list) else []:
            ref = j.get("referenznummer") or j.get("refnr") if isinstance(j, dict) else None
            if ref:
                seen.setdefault(str(ref), j)
    jobs = []
    for ref, j in list(seen.items())[:max_details]:
        detail_url = f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{ref}"
        try:
            det = json.loads(fetch(f"{base}/v4/jobdetails/{base64.b64encode(ref.encode()).decode()}", head))
        except Exception:  # noqa: BLE001 - one broken detail page must not stop the run
            det = {}
        time.sleep(pause)
        try:
            jobs.append(_ba_job(j, det if isinstance(det, dict) else {}, detail_url))
        except Exception:  # noqa: BLE001 - one entry in an unexpected shape must not drop the others
            continue
    return jobs


def _ba_job(j: dict, det: dict, detail_url: str) -> dict:
    place = ((j.get("stellenlokationen") or [{}])[0].get("adresse") or j.get("arbeitsort") or {}).get("ort", "")
    low, high = (_whole(j.get(k)) for k in ("gehaltsspanneVon", "gehaltsspanneBis"))
    external = next((u for u in (det.get("allianzpartnerUrl"), det.get("externeUrl")) if http_url(u)), "")
    return _job(source="Arbeitsagentur", company=j.get("firma") or j.get("arbeitgeber") or "",
                title=j.get("stellenangebotsTitel") or j.get("titel") or "", url=external or detail_url,
                location=place, posted=str(j.get("datumErsteVeroeffentlichung") or "")[:10],
                salary=(f"{low}–{high} €" if high else f"ab {low} €") if low else "",
                text=det.get("stellenangebotsBeschreibung") or "")


def _whole(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0


# ---------------------------------------------------------------- Arbeitnow
def arbeitnow(keywords: list, days: int = 7, fetch=fetch, pages: int = 3) -> list:
    jobs, since = [], _since(days)
    for page in range(1, pages + 1):
        data = json.loads(fetch(f"https://www.arbeitnow.com/api/job-board-api?page={page}"))
        if not isinstance(data, dict):
            break
        for j in data.get("data") or []:
            try:
                posted = dt.date.fromtimestamp(int(j.get("created_at") or 0))
                head = f"{j.get('title')} {' '.join(map(str, j.get('tags') or []))}"
                if posted < since or not _matches(keywords, f"{head} {j.get('description') or ''}"):
                    continue
                jobs.append(_job(source="Arbeitnow", company=j.get("company_name"), title=j.get("title"),
                                 url=j.get("url"), location=j.get("location"), posted=posted.isoformat(),
                                 text=j.get("description"), remote=1 if j.get("remote") else 0))
            except Exception:  # noqa: BLE001 - one entry in an unexpected shape must not drop the others
                continue
        if not (data.get("links") or {}).get("next"):
            break
    return jobs


# ---------------------------------------------------------------- Personio career pages
def personio(slugs: list, keywords: list, fetch=fetch, errors: list | None = None) -> list:
    jobs = []
    for slug in slugs:
        slug = slug.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", slug):
            continue
        try:
            root = ET.fromstring(fetch(f"https://{slug}.jobs.personio.de/xml"))
        except Exception as e:  # noqa: BLE001 - one company without a feed must not drop the others
            if errors is not None:
                errors.append(f"Personio {slug}: {type(e).__name__}")
            continue
        for p in root.iter("position"):
            get = lambda k: (p.findtext(k) or "").strip()  # noqa: E731
            text = "\n\n".join(f"{d.findtext('name') or ''}\n{d.findtext('value') or ''}" for d in p.iter("jobDescription"))
            if not _matches(keywords, get("name") + " " + text):
                continue
            jobs.append(_job(source=f"Personio ({slug})", company=get("subcompany") or slug, title=get("name"),
                             url=f"https://{slug}.jobs.personio.de/job/{get('id')}", location=get("office"),
                             posted=get("createdAt")[:10], text=text))
    return jobs


# ---------------------------------------------------------------- RSS / Atom
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def feed(url: str, keywords: list, days: int = 7, fetch=fetch) -> list:
    root = ET.fromstring(fetch(url))
    host = urllib.parse.urlparse(url).hostname or "feed"
    jobs, since = [], _since(days)
    for item in root.iter():
        if _local(item.tag) not in ("item", "entry"):
            continue
        f = {}
        for child in item:
            name = _local(child.tag)
            if name == "link":
                f.setdefault("link", (child.text or "").strip() or child.get("href", ""))
            else:
                f.setdefault(name, child.text or "")
        link = f.get("link", "")
        if not http_url(link):
            continue
        posted = ""
        raw = f.get("pubdate") or f.get("published") or f.get("updated") or f.get("date") or ""
        try:
            posted = (email.utils.parsedate_to_datetime(raw).date() if "," in raw
                      else dt.date.fromisoformat(raw[:10])).isoformat()
        except (ValueError, TypeError, OverflowError):
            pass
        if posted and posted < since.isoformat():
            continue
        text = f.get("encoded") or f.get("description") or f.get("summary") or f.get("content") or ""
        title = plain(f.get("title", ""))
        if not _matches(keywords, title + " " + text):
            continue
        company = plain(f.get("company") or f.get("creator") or f.get("author") or "")
        jobs.append(_job(source=f"Feed ({host})", company=company, title=title, url=link, posted=posted,
                         location=plain(f.get("location") or f.get("region") or ""), text=text))
    return jobs


def collect(store, fetch=fetch) -> tuple[list, list]:
    """Run every enabled source. Returns (jobs, error messages); one failing source does not stop the others."""
    keywords = store.lines("search.keywords")
    days = store.num("search.days", 7)
    runs, jobs, errors = [], [], []
    if store.flag("sources.ba") and keywords:
        runs.append(("Arbeitsagentur", lambda: arbeitsagentur(
            keywords, store.get("search.location"), store.num("search.radius", 40), days, fetch, errors=errors)))
    if store.flag("sources.arbeitnow"):
        runs.append(("Arbeitnow", lambda: arbeitnow(keywords, days, fetch)))
    if store.lines("sources.personio"):
        runs.append(("Personio", lambda: personio(store.lines("sources.personio"), keywords, fetch, errors=errors)))
    for url in store.lines("sources.rss"):
        runs.append((f"Feed {urllib.parse.urlparse(url).hostname}", lambda url=url: feed(url, keywords, days, fetch)))
    for name, run in runs:
        try:
            jobs += run()
        except Exception as e:  # noqa: BLE001
            # Only the error type: messages can quote feed addresses with credentials in them.
            errors.append(f"{name}: {type(e).__name__}")
    return jobs, errors
