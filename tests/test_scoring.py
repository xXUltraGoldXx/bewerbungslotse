from bewerbungslotse.scoring import ai_score, points_to_fit, rule_score, salary_top

CFG = {"must": ["Python"], "nice": ["Django", "Docker"], "exclude_title": ["Praktikum", "Junior"],
       "exclude_company": ["Zeitarbeit"], "remote": "some", "salary_min": 55000, "location": "Hamburg", "known": {"altefirma"}}


def job(**kw):
    base = {"title": "Python Entwickler", "company": "Neu GmbH", "text": "Django, Docker, Homeoffice möglich",
            "location": "Hamburg", "salary": "", "remote": 0}
    return {**base, **kw}


def test_good_match_scores_high():
    r = rule_score(job(salary="60.000–70.000 €"), CFG)
    assert r["excluded"] == "" and r["fit"] >= 4
    assert any("Python im Titel" in x for x in r["reasons"])


def test_exclusions():
    assert "Titel" in rule_score(job(title="Praktikum Python"), CFG)["excluded"]
    assert "Firma" in rule_score(job(company="Super Zeitarbeit GmbH"), CFG)["excluded"]
    assert "Tracker" in rule_score(job(company="Alte Firma GmbH"), CFG)["excluded"]
    assert "Gehalt" in rule_score(job(salary="40.000 €"), CFG)["excluded"]
    # the wish salary itself must pass the lower bound
    assert rule_score(job(salary="55.000 €"), CFG)["excluded"] == ""


def test_word_boundaries():
    # "Java" must not hit "JavaScript", "Junior" must not hit "Juniorprofessur"-like compounds
    cfg = {**CFG, "must": ["Java"]}
    r = rule_score(job(title="JavaScript Entwickler", text="React"), cfg)
    assert not any("Java" in x and "+" in x for x in r["reasons"])


def test_no_must_keyword_caps_fit():
    r = rule_score(job(title="Entwickler", text="Django Docker Homeoffice remote"), CFG)
    assert r["fit"] <= 2


def test_remote_wish_full():
    cfg = {**CFG, "remote": "full"}
    office = rule_score(job(text="Arbeit im Büro"), cfg)
    remote = rule_score(job(text="100% remote"), cfg)
    assert remote["points"] > office["points"]


def test_helpers():
    assert salary_top("65.000–78.000 €") == 78000
    assert salary_top("nach Vereinbarung") == 0
    assert [points_to_fit(p) for p in (-3, 0, 1, 4, 7, 10, 30)] == [1, 1, 2, 3, 4, 5, 5]


def test_ai_score_parses_and_survives_garbage():
    assert ai_score(job(), "p", "c", lambda s, u: 'Sure: {"fit": 4, "reason": "passt"}') == (4, "passt")
    assert ai_score(job(), "p", "c", lambda s, u: "no json here") is None
    assert ai_score(job(), "p", "c", lambda s, u: '{"fit": 9}') is None

    def boom(s, u):
        raise RuntimeError("down")
    assert ai_score(job(), "p", "c", boom) is None
