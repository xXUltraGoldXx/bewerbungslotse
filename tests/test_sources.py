import datetime as dt
import json
import time

from bewerbungslotse import sources

TODAY = dt.date.today().isoformat()


def test_plain_strips_markup_and_scripts():
    text = sources.plain("<p>Hallo <b>Welt</b></p><script>alert(1)</script><ul><li>eins</li></ul>")
    assert "Hallo Welt" in text and "alert" not in text and "<" not in text


def test_arbeitsagentur():
    calls = []

    def fetch(url, headers=None, timeout=25):
        calls.append(url)
        assert headers == {"X-API-Key": "jobboerse-jobsuche"}
        if "/v6/jobs" in url:
            return json.dumps({"ergebnisliste": [{
                "referenznummer": "10000-1-S", "stellenangebotsTitel": "Python Entwickler", "firma": "Nordlicht GmbH",
                "stellenlokationen": [{"adresse": {"ort": "Hamburg"}}], "datumErsteVeroeffentlichung": TODAY,
                "gehaltsspanneVon": 60000, "gehaltsspanneBis": 70000}]})
        return json.dumps({"stellenangebotsBeschreibung": "<p>Python, Django. Bewerbung an jobs@nordlicht.example</p>",
                           "externeUrl": "https://nordlicht.example/jobs/1"})

    jobs = sources.arbeitsagentur(["Python", "Django"], "Hamburg", 30, 7, fetch, pause=0)
    assert len(jobs) == 1  # same reference from two keywords is one job
    j = jobs[0]
    assert (j["company"], j["location"], j["email"]) == ("Nordlicht GmbH", "Hamburg", "jobs@nordlicht.example")
    assert j["url"] == "https://nordlicht.example/jobs/1" and j["salary"] == "60000–70000 €"
    assert "wo=Hamburg" in calls[0] and "umkreis=30" in calls[0]


def test_arbeitnow_filters_age_and_keywords():
    now = int(time.time())
    page = {"data": [
        {"title": "Python Dev", "company_name": "A", "url": "https://a.example/1", "location": "Berlin",
         "created_at": now, "description": "<p>Django</p>", "remote": True, "tags": []},
        {"title": "Old Python Dev", "company_name": "B", "url": "https://a.example/2", "created_at": now - 90 * 86400,
         "description": "", "tags": []},
        {"title": "Gärtner", "company_name": "C", "url": "https://a.example/3", "created_at": now, "description": "", "tags": []},
    ], "links": {"next": None}}
    jobs = sources.arbeitnow(["python"], 7, lambda url, **kw: json.dumps(page))
    assert [j["company"] for j in jobs] == ["A"] and jobs[0]["remote"] == 1


def test_personio_rejects_bad_slugs():
    xml = ("<workzag-jobs><position><id>7</id><name>Backend Entwickler</name><office>Köln</office>"
           "<createdAt>2026-01-05T10:00:00+00:00</createdAt><jobDescriptions><jobDescription><name>Aufgaben</name>"
           "<value><![CDATA[<p>Python</p>]]></value></jobDescription></jobDescriptions></position></workzag-jobs>")
    urls = []

    def fetch(url, **kw):
        urls.append(url)
        return xml

    jobs = sources.personio(["fabelwerk", "evil.example/x", "../etc", "a b"], ["python"], fetch)
    assert urls == ["https://fabelwerk.jobs.personio.de/xml"]
    assert jobs[0]["url"] == "https://fabelwerk.jobs.personio.de/job/7" and jobs[0]["location"] == "Köln"


def test_feed_rss_and_atom():
    rss = f"""<rss><channel><item><title>Python Engineer</title><link>https://x.example/1</link>
    <description>&lt;p&gt;Remote&lt;/p&gt;</description><pubDate>{dt.datetime.now(dt.timezone.utc):%a, %d %b %Y %H:%M:%S +0000}</pubDate></item>
    <item><title>Python alt</title><link>https://x.example/2</link><pubDate>Mon, 01 Jan 2018 10:00:00 +0000</pubDate></item>
    <item><title>Python böse</title><link>javascript:alert(1)</link></item></channel></rss>"""
    jobs = sources.feed("https://x.example/feed", ["python"], 7, lambda url, **kw: rss)
    assert [j["url"] for j in jobs] == ["https://x.example/1"] and jobs[0]["text"] == "Remote"
    atom = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Python Dev</title>
    <link href="https://y.example/9"/><updated>{TODAY}T08:00:00Z</updated><summary>Text</summary></entry></feed>"""
    jobs = sources.feed("https://y.example/atom", [], 7, lambda url, **kw: atom)
    assert jobs[0]["url"] == "https://y.example/9" and jobs[0]["posted"] == TODAY


def test_collect_keeps_going_when_a_source_fails(store):
    store.set("search.keywords", "python")
    store.set("sources.rss", "https://ok.example/feed")

    def fetch(url, headers=None, timeout=25):
        if "ok.example" in url:
            return "<rss><channel><item><title>Python</title><link>https://ok.example/1</link></item></channel></rss>"
        raise OSError("down")

    jobs, errors = sources.collect(store, fetch)
    assert len(jobs) == 1 and len(errors) == 2 and "down" not in " ".join(errors)


def test_bad_characters_from_a_source_are_removed():
    job = sources._job(title="Dev\x01 \ud800Ops", company="A\x00B", text="ok\x02", url="https://a.example/1")
    assert (job["title"], job["company"], job["text"]) == ("Dev Ops", "AB", "ok")
    job["title"].encode("utf-8")


def test_one_failing_company_or_term_keeps_the_rest():
    xml = "<workzag-jobs><position><id>1</id><name>Python</name></position></workzag-jobs>"

    def fetch(url, headers=None, timeout=25):
        if "kaputt" in url or "was=Fehler" in url:
            raise OSError("404 https://user:GEHEIMPW@x.example/?token=GEHEIMTOK")
        return xml if "personio" in url else json.dumps({"ergebnisliste": [
            {"referenznummer": "1", "stellenangebotsTitel": "Python", "firma": "A"}]})

    errors = []
    assert len(sources.personio(["kaputt", "gut"], [], fetch, errors=errors)) == 1
    assert len(sources.arbeitsagentur(["Fehler", "Python"], fetch=fetch, pause=0, errors=errors)) == 1
    assert len(errors) == 2 and "GEHEIM" not in " ".join(errors)


def test_redirects_drop_api_key_and_refuse_other_schemes():
    import urllib.request
    handler = sources._Redirects()
    req = urllib.request.Request("https://a.example/x", headers={"X-API-Key": "k", "User-Agent": "ua"})
    new = handler.redirect_request(req, None, 302, "Found", {}, "https://b.example/other")
    assert "X-api-key" not in new.headers and not any(k.lower() == "x-api-key" for k in new.headers)
    same = handler.redirect_request(req, None, 302, "Found", {}, "https://a.example/y")
    assert any(k.lower() == "x-api-key" for k in same.headers)
    for target in ("ftp://a.example/x", "file:///etc/passwd", "http://127.0.0.1:9/x", "http://[::1]/x",
                   "http://localhost/x", "http://10.0.0.5/x", "http://169.254.169.254/latest"):
        try:
            handler.redirect_request(req, None, 302, "Found", {}, target)
        except Exception:
            continue
        raise AssertionError(target)


def test_odd_shapes_from_the_job_board_keep_the_rest():
    good = {"referenznummer": "1", "stellenangebotsTitel": "Python", "firma": "A", "gehaltsspanneVon": "ab 50"}

    def answers(first):
        def fetch(url, headers=None, timeout=25):
            return json.dumps(first if "/v6/" in url else ["not", "a", "dict"])
        return fetch
    assert sources.arbeitsagentur(["x"], fetch=answers([]), pause=0) == []
    jobs = sources.arbeitsagentur(["x"], fetch=answers({"ergebnisliste": ["text", 5, good, {"referenznummer": 7}]}), pause=0)
    assert [j["title"] for j in jobs] == ["Python", ""]


def test_one_odd_entry_keeps_the_rest_of_the_board():
    import time
    good = {"title": "Python Dev", "company_name": "A", "url": "https://a.example/1", "created_at": int(time.time()), "description": "x"}
    odd = ["text", {**good, "created_at": "heute"}, {**good, "created_at": 10 ** 20}, {**good, "tags": [1]},
           {**good, "description": ["liste"], "title": "Python Liste"}]
    jobs = sources.arbeitnow([], fetch=lambda *a, **k: json.dumps({"data": odd + [good]}))
    assert "Python Dev" in [j["title"] for j in jobs]
    assert sources.arbeitnow([], fetch=lambda *a, **k: "[]") == []
    rss = ("<rss><channel><item><title>A</title><link>https://a.example/1</link><pubDate>Mon, 05 Jan 2026 10:00:00 +99999999999999</pubDate></item>"
           "<item><title>B</title><link>https://b.example/1</link></item></channel></rss>")
    assert "B" in [j["title"] for j in sources.feed("https://f.example/rss", [], fetch=lambda *a, **k: rss)]
    assert sources._ba_job({"gehaltsspanneVon": 50000}, {}, "https://x.example")["salary"] == "ab 50000 €"
    assert sources._ba_job({"gehaltsspanneVon": 50000.0, "gehaltsspanneBis": "60000"}, {}, "https://x.example")["salary"] == "50000–60000 €"
    for host in ("127.1", "2130706433", "localhost.", "0x7f.1", "[::ffff:127.0.0.1]"):
        assert sources._internal(host), host
    assert not sources._internal("jobs.example.org") and not sources._internal("93.184.216.34")


def test_broken_links_are_dropped_not_fatal():
    rss = ("<rss><channel><item><title>Python A</title><link>https://[x</link></item>"
           "<item><title>Python B</title><link>https://b.example/1</link></item></channel></rss>")
    jobs = sources.feed("https://f.example/rss", [], fetch=lambda *a, **k: rss)
    assert [j["title"] for j in jobs] == ["Python B"]
    assert sources.http_url("https://[x") == "" and sources._job(url="https://[x")["url"] == ""


def test_fetch_refuses_other_schemes():
    for url in ("file:///etc/passwd", "ftp://x.example/a"):
        try:
            sources.fetch(url)
        except ValueError:
            continue
        raise AssertionError(url)
