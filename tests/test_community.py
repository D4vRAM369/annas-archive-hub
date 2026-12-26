"""Tests de las fuentes nuevas y de la votación en GitHub (sin red)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import core.community_votes as cv
import core.social_crawler as sc
import core.voter as voter_mod
import core.wikipedia_crawler as wiki
import run


class R:
    def __init__(self, data, status=200): self._d, self.status_code, self.text = data, status, ""
    def json(self): return self._d


# ── Fuentes ───────────────────────────────────────────────────────────────────
def test_wikipedia_reads_only_the_infobox_website_field(monkeypatch):
    text = ("{{Infobox website\n| name = Library Genesis\n| website = {{ubl||libgen.bz|randombook.org}}\n"
            "| type = x <ref>https://libgen.org/old</ref>\n}}\nBody libgen.gl")
    monkeypatch.setattr(wiki, "WIKIPEDIA_PAGES", ["Library_Genesis"])
    monkeypatch.setattr(wiki.requests, "get", lambda *a, **k: R({"parse": {"wikitext": text}}))
    assert wiki.crawl_wikipedia() == ["libgen.bz"]

def test_wikipedia_failure_returns_empty(monkeypatch):
    monkeypatch.setattr(wiki.requests, "get", lambda *a, **k: R({}, 503))
    assert wiki.crawl_wikipedia() == []

def test_lemmy_reads_posts_and_comments(monkeypatch):
    data = {"posts": [{"post": {"name": "libgen.fun is up", "body": None, "url": "https://libgen.li/"}}],
            "comments": [{"comment": {"content": "working mirror: welib.gl"}}]}
    monkeypatch.setattr(sc.requests, "get", lambda *a, **k: R(data))
    assert set(sc._crawl_lemmy()) == {"libgen.fun", "libgen.li", "welib.gl"}

def test_mastodon_uses_hashtag_timeline(monkeypatch):
    urls = []
    monkeypatch.setattr(sc.requests, "get",
                        lambda url, **k: urls.append(url) or R([{"content": "<p>mirror <b>libgen.fun</b></p>"}]))
    assert set(sc._crawl_mastodon()) == {"libgen.fun"}
    assert all("/api/v1/timelines/tag/" in u for u in urls)


# ── Recuento de votos ─────────────────────────────────────────────────────────
OLD, NEW = "2020-01-01T00:00:00Z", "2999-01-01T00:00:00Z"

def vote(user, content, kind="User"): return {"user": {"login": user, "type": kind}, "content": content}

def github(monkeypatch, reactions, issue=None, created=None, issues=()):
    """Simula la API de GitHub. Devuelve la lista de issues creados."""
    posted = []
    cv.seeded, cv.patched = [], []
    def api(method, path, **kw):
        if method == "patch":
            cv.patched.append(kw["json"]["body"]); return {}
        if method == "post" and path.endswith("/reactions"):
            cv.seeded.append((path.split("/")[-2], kw["json"]["content"])); return {}
        if method == "post":
            posted.append(kw["json"]); return {"number": 100 + len(posted)}
        if path.startswith("/users/"): return {"created_at": (created or {}).get(path[7:], OLD)}
        if path.endswith("/reactions"): return reactions if kw["params"]["page"] == 1 else []
        if path.endswith("/issues"): return list(issues)
        return issue or {"state": "open"}
    monkeypatch.setenv("GITHUB_TOKEN", "t"); monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(cv, "_api", api)
    return posted

@pytest.fixture
def voter(tmp_path, monkeypatch):
    monkeypatch.setattr(voter_mod, "DOMAINS_FILE", str(tmp_path / "d" / "domains.json"))
    v = voter_mod.Voter()
    v.send_to_review("libgen.fun")
    return v

def synced(voter):
    voter.domains["libgen.fun"]["issue"] = 1
    cv.sync_votes(voter)
    d = voter.domains["libgen.fun"]
    return d["votes"], d["verified"], d["rejected"]

def test_three_net_votes_approve(monkeypatch, voter):
    github(monkeypatch, [vote(u, "+1") for u in "abcd"] + [vote("e", "-1")])
    assert synced(voter) == (3, True, False)
    assert voter_mod.Voter().get_verified() == ["libgen.fun"]  # queda guardado

def test_two_votes_are_not_enough(monkeypatch, voter):
    github(monkeypatch, [vote("a", "+1"), vote("b", "+1"), vote("c", "heart")])
    assert synced(voter) == (2, False, False)

def test_negative_votes_reject(monkeypatch, voter):
    github(monkeypatch, [vote(u, "-1") for u in "abc"])
    assert synced(voter) == (-3, False, True)
    assert voter.get_rejected() == ["libgen.fun"] and voter.get_pending() == []

def test_approval_is_lost_if_votes_drop(monkeypatch, voter):
    voter.domains["libgen.fun"]["verified"] = True
    github(monkeypatch, [vote("a", "+1")])
    assert synced(voter) == (1, False, False)

def test_bots_new_accounts_and_double_votes_do_not_count(monkeypatch, voter):
    github(monkeypatch, [vote("bot", "+1", "Bot"), vote("new", "+1"), vote("both", "+1"),
                         vote("both", "-1"), vote("ok", "+1")], created={"new": NEW})
    assert synced(voter) == (1, False, False)

@pytest.mark.parametrize("reason,expected", [("completed", (0, True, False)), ("not_planned", (0, False, True))])
def test_closing_the_issue_overrides_votes(monkeypatch, voter, reason, expected):
    github(monkeypatch, [], issue={"state": "closed", "state_reason": reason})
    assert synced(voter) == expected

def test_api_failure_keeps_previous_state(monkeypatch, voter):
    github(monkeypatch, [])
    voter.domains["libgen.fun"].update(verified=True, votes=5, rejected=False)
    monkeypatch.setattr(cv, "_api", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("caída")))
    assert synced(voter) == (5, True, False)


# ── Apertura de votaciones ────────────────────────────────────────────────────
def test_opens_one_issue_with_disclaimer_and_no_link(monkeypatch, voter):
    posted = github(monkeypatch, [])
    cv.open_vote_issues(voter); cv.open_vote_issues(voter)
    assert len(posted) == 1 and voter.domains["libgen.fun"]["issue"] == 101
    body = posted[0]["body"]
    assert "`libgen.fun`" in body and "https://libgen.fun" not in body
    assert "Experimental" in body and "PowerShell" in body and "👍 0 · 👎 0" in body

def test_new_issue_gets_both_vote_buttons(monkeypatch, voter):
    github(monkeypatch, [])
    cv.open_vote_issues(voter)
    assert cv.seeded == [("101", "+1"), ("101", "-1")]

def test_old_issue_gets_buttons_and_current_text(monkeypatch, voter):
    github(monkeypatch, [], issue={"state": "open", "body": "texto antiguo"})
    synced(voter)
    assert cv.seeded == [("1", "+1"), ("1", "-1")]
    assert len(cv.patched) == 1 and "👍 0 · 👎 0" in cv.patched[0]

def test_issue_shows_real_votes_without_the_bot(monkeypatch, voter):
    github(monkeypatch, [vote("bot", "+1", "Bot"), vote("bot", "-1", "Bot"), vote("a", "+1"),
                         vote("b", "+1"), vote("c", "-1"), vote("new", "-1")], created={"new": NEW})
    assert synced(voter) == (1, False, False)
    assert cv.seeded == []  # los botones ya estaban
    assert "👍 2 · 👎 1" in cv.patched[0]

def test_closed_issue_is_not_edited(monkeypatch, voter):
    github(monkeypatch, [], issue={"state": "closed", "state_reason": "completed"})
    synced(voter)
    assert cv.seeded == [] and cv.patched == []

def test_bot_labelled_as_user_is_recognized_by_login(monkeypatch, voter):
    # Visto en la API real: github-actions[bot] llega con type "User"
    github(monkeypatch, [vote("github-actions[bot]", "+1"), vote("a", "+1")],
           issue={"state": "open"})
    assert synced(voter) == (1, False, False)
    assert cv.seeded == [("1", "-1")]  # solo repone el botón que falta

def test_reuses_existing_issue(monkeypatch, voter):
    posted = github(monkeypatch, [], issues=[{"number": 7, "title": cv.issue_title("libgen.fun")}])
    cv.open_vote_issues(voter)
    assert posted == [] and voter.domains["libgen.fun"]["issue"] == 7

def test_limits_new_issues_per_run(monkeypatch, voter):
    posted = github(monkeypatch, [])
    for i in range(20): voter.send_to_review(f"libgen.t{'a' * (i + 1)}")
    cv.open_vote_issues(voter)
    assert len(posted) == cv.MAX_NEW_ISSUES

def test_known_mirrors_are_not_put_to_vote(monkeypatch, voter):
    voter.domains.clear(); voter.propose("libgen.la", "auto-crawler")
    posted = github(monkeypatch, [])
    cv.open_vote_issues(voter)
    assert posted == []

def test_without_token_does_nothing(monkeypatch, voter):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(cv, "_api", lambda *a, **k: pytest.fail("no debe llamar a GitHub"))
    cv.sync_votes(voter); cv.open_vote_issues(voter)


@pytest.mark.parametrize("lang,word", [("es", "experimental"), ("en", "experimental")])
def test_readme_lists_community_domains_with_disclaimer(lang, word):
    out = run.render_domains({}, [], lang, community=["https://libgen.fun/"])
    assert "[libgen.fun](https://libgen.fun/)" in out and word in out.lower()
    assert word not in run.render_domains({}, [], lang).lower()
