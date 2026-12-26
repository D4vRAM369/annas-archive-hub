"""Tests para classify() de core/domain_tester.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.domain_tester import classify


def test_annas_by_host():
    assert classify("https://annas-archive.gl/", "") == "annas_archive"

def test_annas_by_content_on_redirect():
    assert classify("https://otro.example/", "<html><title>Anna’s Archive</title></html>") == "annas_archive"

def test_libgen_not_annas():
    assert classify("https://libgen.la/", "<title>Library Genesis</title>") == "libgen"

def test_unknown_discarded():
    assert classify("https://titansearch.top/", "<html>buy now</html>") is None

def test_body_mention_is_not_enough():
    html = "<title>Library Genesis</title><a>Anna's Archive</a>"
    assert classify("https://libgen.la/", html) == "libgen"


def test_zlibrary_by_host():
    assert classify("https://z-lib.gd/", "") == "zlibrary"


def test_cid_v0_to_v1_known_pair():
    from core.ipfs_publisher import cid_v0_to_v1
    # par real (CID de Pinata -> link inbrowser.link verificado por el usuario)
    assert cid_v0_to_v1("QmYdbTjHZvZfDGY53ZmkPy89hYV1apP5KCWpKmoiPpv3Vh") == \
        "bafybeiey5qjbkc3km7zardukvolpsvvcerxpxw4sn5luhng4dbcoglpeaa"


def test_render_domains_groups_and_sorts():
    import run
    out = run.render_domains(
        {"annas_archive": ["https://annas-archive.pk/", "https://annas-archive.gl/"],
         "libgen": ["https://libgen.la/"], "zlibrary": ["https://welib.org/"]},
        ["z-lib.gl"], "es")
    assert out.index("annas-archive.gl") < out.index("annas-archive.pk") < out.index("libgen.la")
    assert "welib.org" in out and "z-lib.gl" in out and "Activo" in out


def test_render_domains_skips_empty_service():
    import run
    out = run.render_domains({"annas_archive": ["https://annas-archive.gl/"]}, ["z-lib.gl"], "en")
    assert "Libgen" not in out and "### Z-Library" not in out and "z-lib.gl" in out


# ── Detección de la página de cierre (Anna's Archive, 2026-12-16) ─────────────
from core.domain_tester import is_shutdown_page, shutdown_reason, DomainTester

LIVE_HOME = ('<title>Anna’s Archive</title><form action="/search" method="get">'
             '<input name="q"></form><a href="/md5/0123abcd">Book</a>')
GOODBYE = ("<title>Anna’s Archive</title><h1>Goodbye</h1>"
           "<p>This will likely be the end of Anna's Archive.</p>")


def test_live_homepage_is_not_shutdown():
    assert not is_shutdown_page("annas_archive", LIVE_HOME)

def test_absolute_search_link_counts_as_live():
    assert not is_shutdown_page("annas_archive", '<a href="https://annas-archive.gl/search?q=x">s</a>')

def test_goodbye_page_is_shutdown():
    assert is_shutdown_page("annas_archive", GOODBYE)
    assert shutdown_reason(GOODBYE) == "página de despedida"

def test_page_without_search_is_shutdown_even_without_phrases():
    html = "<title>Anna’s Archive</title><p>Maintenance</p>"
    assert is_shutdown_page("annas_archive", html)
    assert shutdown_reason(html) == "sin buscador"

PARKED = ('<html><head><title>annas-archive.li</title></head><body>'
          '<a href="https://annas-archive.li/?tr_uuid=2026-x&amp;sig=abc">Click here to enter</a>'
          '<script src="https://ads.example/x.js"></script></body></html>')

def test_parked_ad_page_is_flagged_as_parked():
    from core.domain_tester import classify
    assert classify("https://annas-archive.li/", PARKED) == "annas_archive"
    assert is_shutdown_page("annas_archive", PARKED)
    assert shutdown_reason(PARKED) == "dominio aparcado/publicidad"

def test_other_services_never_flagged():
    assert not is_shutdown_page("libgen", "<title>Library Genesis</title>")
    assert not is_shutdown_page("zlibrary", "")


class _Resp:
    def __init__(self, url, text, status=200):
        self.url, self.text, self.status_code = url, text, status


def _tester_with(monkeypatch, pages):
    import core.domain_tester as dt
    monkeypatch.setattr(dt.requests, "get", lambda url, **kw: pages[url])
    return DomainTester()

def test_tester_discards_goodbye_and_records_it(monkeypatch):
    t = _tester_with(monkeypatch, {
        "https://annas-archive.li": _Resp("https://annas-archive.li/", GOODBYE),
        "https://annas-archive.gl": _Resp("https://annas-archive.gl/", LIVE_HOME),
    })
    active = t.test_multiple(["annas-archive.li", "annas-archive.gl"])
    assert active == ["https://annas-archive.gl/"]
    assert t.by_service == {"annas_archive": ["https://annas-archive.gl/"]}
    assert t.shutdown == {"annas_archive": ["https://annas-archive.li/"]}


def test_render_hides_not_working_domains_and_shows_notice():
    import run
    out = run.render_domains({"libgen": ["https://libgen.la/"]}, ["z-lib.gl"], "es",
                             {"annas_archive": ["https://annas-archive.li/"]})
    assert "### Anna's Archive" in out and "Ningún dominio funciona" in out
    assert "annas-archive.li" not in out  # no se enlaza un dominio aparcado
    assert "| [libgen.la](https://libgen.la/) | ✅ Activo |" in out

def test_render_ignores_not_working_when_service_has_active():
    import run
    out = run.render_domains({"annas_archive": ["https://annas-archive.gl/"]}, [], "en",
                             {"annas_archive": ["https://annas-archive.li/"]})
    assert "| [annas-archive.gl](https://annas-archive.gl/) | ✅ Active |" in out
    assert "annas-archive.li" not in out and "No working domain" not in out

def test_readme_updates_when_annas_only_has_shutdown(tmp_path, monkeypatch):
    import run
    monkeypatch.chdir(tmp_path)
    (tmp_path / "README.md").write_text(
        "x\n<!-- DOMAINS:START -->\n| annas-archive.li | ✅ Active |\n<!-- DOMAINS:END -->\n",
        encoding="utf-8")
    run.update_readme_domains({}, ["z-lib.gl"], {"annas_archive": ["https://annas-archive.li/"]})
    text = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "annas-archive.li" not in text
    assert "No working domain" in text

def _readme(tmp_path, monkeypatch, text):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "README.md").write_text(text, encoding="utf-8")
    return tmp_path / "README.md"

def test_readme_untouched_when_nothing_responds(tmp_path, monkeypatch):
    import run
    original = "<!-- DOMAINS:START -->\nold\n<!-- DOMAINS:END -->\n"
    readme = _readme(tmp_path, monkeypatch, original)
    run.update_readme_domains({}, [], {})
    assert readme.read_text(encoding="utf-8") == original

def test_readme_updates_libgen_even_if_annas_is_gone(tmp_path, monkeypatch):
    import run
    readme = _readme(tmp_path, monkeypatch,
                     "<!-- DOMAINS:START -->\n| libgen.la | old |\n<!-- DOMAINS:END -->\n")
    run.update_readme_domains({"libgen": ["https://libgen.bz/"]}, [], {})
    text = readme.read_text(encoding="utf-8")
    assert "libgen.bz" in text and "libgen.la" not in text
    assert "### Anna's Archive" in text and "No working domain" in text


# ── Dominios bloqueados: se valida también el destino de la redirección ───────
def test_is_blocked_matches_host_and_subdomains_only():
    from core.domain_tester import is_blocked
    for host in ("zlibrary.sk", "www.zlibrary.sk", "ZLIBRARY.SK", "zlibrary.sk."):
        assert is_blocked(host)
    assert not is_blocked("notzlibrary.sk") and not is_blocked("z-library.sk")

def test_redirect_to_blocked_domain_is_discarded(monkeypatch):
    for final in ("https://zlibrary.sk/", "https://www.zlibrary.sk:443/verify"):
        t = _tester_with(monkeypatch, {"https://z-lib.example": _Resp(final, "<title>Z-Library</title>")})
        assert t.test_multiple(["z-lib.example"]) == []
        assert t.by_service == {} and t.shutdown == {}

def test_blocked_candidate_is_never_requested(monkeypatch):
    t = _tester_with(monkeypatch, {})
    monkeypatch.setattr(t, "test_domain", lambda d: (_ for _ in ()).throw(AssertionError(d)))
    assert t.test_multiple(["www.zlibrary.sk"]) == []


def test_report_includes_notice_and_legal_libraries(tmp_path):
    import json
    from core.ipfs_publisher import IPFSPublisher
    pub = IPFSPublisher()
    pub.report_file = str(tmp_path / "report.json")
    pub._write_report([], ["z-lib.gl"], {"libgen": ["https://libgen.la/"]},
                      {"annas_archive": ["https://annas-archive.li/"]})
    r = json.loads(open(pub.report_file, encoding="utf-8").read())
    assert r["annas_archive_notice"]["status"] == "shut_down"
    assert r["annas_archive_notice"]["date"] == "2026-12-16"
    names = [lib["name"] for lib in r["legal_libraries"]]
    assert "Project Gutenberg" in names and len(names) == 7
    assert all(u.startswith("https://") for lib in r["legal_libraries"] for u in lib["urls"])
    # bilingüe: español por defecto, inglés aparte
    assert all(lib["content"] and lib["content_en"] for lib in r["legal_libraries"])
    n = r["annas_archive_notice"]
    assert n["summary"].startswith("Anna's Archive quedó") and n["en"]["summary"].startswith("Anna's Archive went")
    assert r["status_trackers"] == ["https://open-slum.org", "https://open-slum.pages.dev"]
    assert r["not_working"] == {"annas_archive": ["https://annas-archive.li/"]}


def test_render_domains_are_markdown_links():
    import run
    out = run.render_domains({"libgen": ["https://libgen.bz/"]}, ["z-lib.gl", "1lib.sk"], "en")
    assert "| [libgen.bz](https://libgen.bz/) |" in out
    assert "[z-lib.gl](https://z-lib.gl/), [1lib.sk](https://1lib.sk/)" in out
