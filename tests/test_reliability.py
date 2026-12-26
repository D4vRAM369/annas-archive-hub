"""Tests de fiabilidad: imitadores, aparcados, reintentos y aviso de publicación (sin red)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import run
import core.domain_tester as dt
from core.domain_extractor import extract_domains


class Resp:
    def __init__(self, url, text="", status=200):
        self.url, self.text, self.status_code = url, text, status


def make_tester(monkeypatch, *responses, trusted=(), vetted=None):
    """Tester cuyas peticiones devuelven `responses` en orden; anota las esperas."""
    queue, waits = list(responses), []
    monkeypatch.setattr(dt.requests, "get", lambda url, **kw: queue.pop(0))
    monkeypatch.setattr(dt.time, "sleep", waits.append)
    t = dt.DomainTester(trusted=trusted, vetted=vetted)
    t.queue, t.waits = queue, waits
    return t


# ── Imitadores ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("service,host", [
    # Mirrors legítimos publicados por el bot entre abril y diciembre de 2026
    ("annas_archive", "annas-archive.gl"), ("annas_archive", "annas-archive.li"),
    ("libgen", "libgen.la"), ("libgen", "libgen.vg"), ("libgen", "www.libgen.bz"),
    ("zlibrary", "welib.org"), ("zlibrary", "welib.gl"), ("zlibrary", "z-lib.gl"),
])
def test_known_mirrors_are_trusted(service, host):
    assert dt.is_trusted_host(service, host)

@pytest.mark.parametrize("service,host", [
    ("libgen", "libgen-free-login.sk"), ("libgen", "libgen.evil.sk"), ("libgen", "mylibgen.la"),
    ("annas_archive", "annas-archive-login.gl"), ("annas_archive", "otro.example"),
    ("zlibrary", "z-library.example"),  # nombre exacto, como lo tenía zlibrary.sk
])
def test_impostors_are_not_trusted(service, host):
    assert not dt.is_trusted_host(service, host)

def test_impostor_goes_to_review_not_to_report(monkeypatch):
    t = make_tester(monkeypatch, Resp("https://libgen-free-login.sk/", "<title>Libgen</title>"))
    assert t.test_multiple(["libgen-free-login.sk"]) == []
    assert t.by_service == {} and t.shutdown == {}
    assert t.review == ["libgen-free-login.sk"]

def test_approved_host_is_published_apart_as_experimental(monkeypatch):
    t = make_tester(monkeypatch, Resp("https://z-library.example/"), trusted=["z-library.example"])
    assert t.test_multiple(["z-library.example"]) == ["https://z-library.example/"]
    assert t.community == ["https://z-library.example/"] and t.by_service == {}

def test_exact_name_seen_only_in_open_sources_needs_review(monkeypatch):
    t = make_tester(monkeypatch, Resp("https://libgen.fun/"), vetted={"libgen.la"})
    assert t.test_multiple(["libgen.fun"]) == [] and t.review == ["libgen.fun"]

@pytest.mark.parametrize("candidate,final", [
    ("libgen.la", "https://libgen.la/"),        # ya conocido
    ("libgen.fun", "https://www.libgen.la/"),   # redirige a uno conocido
    ("libgen.la", "https://libgen.bz/"),        # uno conocido redirige a otro nombre exacto
])
def test_vetted_origin_or_destination_is_published(monkeypatch, candidate, final):
    t = make_tester(monkeypatch, Resp(final), vetted={"libgen.la"})
    assert t.test_multiple([candidate]) == [final] and t.by_service == {"libgen": [final]}

def test_same_destination_is_listed_once(monkeypatch):
    t = make_tester(monkeypatch, *[Resp("https://welib.gl/")] * 2)
    assert t.test_multiple(["welib.org", "welib.gl"]) == ["https://welib.gl/"]
    assert t.by_service == {"zlibrary": ["https://welib.gl/"]}

def test_parked_libgen_is_not_active(monkeypatch):
    t = make_tester(monkeypatch, Resp("https://libgen.gl/", "<title>libgen.gl</title><a>Click here to enter</a>"))
    assert t.test_multiple(["libgen.gl"]) == []
    assert t.shutdown == {"libgen": ["https://libgen.gl/"]}

def test_book_title_with_parked_is_not_a_parked_domain():
    assert not dt.is_shutdown_page("libgen", "<title>Library Genesis</title><a>Parked Cars</a>")


# ── Reintentos ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("status", [429, 503])
def test_temporary_error_is_retried_with_wait(monkeypatch, status):
    t = make_tester(monkeypatch, Resp("https://libgen.la/", status=status), Resp("https://libgen.la/"))
    assert t.test_domain("libgen.la") == "https://libgen.la/"
    assert len(t.waits) == 1

def test_temporary_error_gives_up(monkeypatch):
    t = make_tester(monkeypatch, *[Resp("https://libgen.la/", status=503)] * 3)
    assert t.test_domain("libgen.la") is None
    assert t.queue == [] and len(t.waits) == 2

def test_permanent_error_is_not_retried(monkeypatch):
    t = make_tester(monkeypatch, Resp("https://libgen.la/", status=404))
    assert t.test_domain("libgen.la") is None and t.waits == []


def test_extracts_li_domains():
    assert extract_domains("new mirror annas-archive.li") == ["annas-archive.li"]
    assert extract_domains("mirror https://libgen.li/ up") == ["libgen.li"]
    assert extract_domains("book mirror.list") == []


# ── Pipeline completo ─────────────────────────────────────────────────────────
def pipeline(monkeypatch, tmp_path, cid, key="k"):
    """Ejecuta run.main() con todo simulado. Devuelve (candidatos, propuestos, salida)."""
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    seen, proposed = [], []

    class Voter:
        domains = {"libgen.vg": {"verified": False}, "zlibrary.sk": {"verified": False}}
        def get_verified(self): return []
        def get_rejected(self): return []
        def propose(self, domain, proposed_by): proposed.append((domain, proposed_by))
        def send_to_review(self, domain): proposed.append((domain, "needs-review"))

    class Publisher:
        pinata_key = pinata_secret = key
        def publish_report(self, *a, **k): return cid
        def get_current_hash(self): return "QmOld"

    def test_multiple(self, domains):
        seen.extend(domains)
        self.review = ["libgen-x.sk"]
        return []

    monkeypatch.setattr(run, "Voter", Voter)
    monkeypatch.setattr(run, "IPFSPublisher", Publisher)
    monkeypatch.setattr(run, "crawl_open_slum", lambda: [])
    monkeypatch.setattr(run, "crawl_wikipedia", lambda: [])
    monkeypatch.setattr(run, "sync_votes", lambda voter: None)
    monkeypatch.setattr(run, "open_vote_issues", lambda voter: None)
    monkeypatch.setattr(run.SocialCrawler, "crawl_all", lambda self: [])
    monkeypatch.setattr(run.DomainTester, "test_multiple", test_multiple)
    run.main()
    return seen, proposed, out.read_text()

def test_saved_domains_are_retested_and_review_is_stored(monkeypatch, tmp_path):
    seen, proposed, _ = pipeline(monkeypatch, tmp_path, "QmNew")
    assert "libgen.vg" in seen and "zlibrary.sk" not in seen
    assert proposed == [("libgen-x.sk", "needs-review")]

@pytest.mark.parametrize("cid,key,failed", [("QmNew", "k", "false"), (None, "k", "true"), (None, "", "false")])
def test_publish_failure_is_reported(monkeypatch, tmp_path, cid, key, failed):
    # Sin credenciales publicar es opcional: no cuenta como fallo
    assert f"publish_failed={failed}\n" in pipeline(monkeypatch, tmp_path, cid, key)[2]
