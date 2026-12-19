import httpx

from atlas.compliance import ComplianceGate
from atlas.v2.models import Document, Job
from atlas.v2.profile import Profile
from atlas.v2.reader import page_text, read_pages
from atlas.v2.registry import Registry
from atlas.v2.research import _channels_for, collect
from atlas.v2.store import MemoryBackend

HOME = (b"<html><head><script>var x=1</script></head><body><nav>Menu</nav><h1>Rotodyne</h1>"
        b"<p>Rotodyne was founded in 2016.</p><a href='/about'>About us</a><a href='/blog'>Blog</a></body></html>")
ABOUT = b"<html><body><p>Rotodyne is headquartered in Espoo, Finland.</p></body></html>"


def gate():
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/":
            return httpx.Response(200, headers={"content-type": "text/html"}, content=HOME)
        if path == "/about":
            return httpx.Response(200, headers={"content-type": "text/html"}, content=ABOUT)
        if path == "/file.pdf":
            return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")
        return httpx.Response(404)
    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": "t"})
    return ComplianceGate([], client=client, min_delay=0, contact_email="test@example.com")


def reg():
    return Registry(MemoryBackend(), refused=lambda: set())


def test_page_text_is_visible_text_only():
    t = page_text(HOME)
    assert "Rotodyne was founded in 2016." in t and "Menu" not in t and "var x" not in t
    assert page_text(b"") == ""


def test_reads_text_adds_own_site_pages_and_skips_pdf_and_blocked():
    r = reg(); r.reject("https://blocked.example.org/x")
    docs = [Document(doc_id="a", url="https://rotodyne.example.com/", channel="own_site"),
            Document(doc_id="b", url="https://rotodyne.example.com/file.pdf", channel="news"),
            Document(doc_id="c", url="https://blocked.example.org/x", channel="news")]
    out = read_pages(docs, r, gate=gate())
    assert "founded in 2016" in out[0].text and out[1].text == "" and out[2].text == ""
    extra = [d for d in out if d.url.endswith("/about")]
    assert extra and "Espoo" in extra[0].text and extra[0].channel == "own_site"
    assert not any(d.url.endswith("/blog") for d in out)  # only about / company / contact style pages


def test_text_is_never_saved():
    d = Document(doc_id="a", url="https://x.example.com/", channel="own_site", text="secret page")
    assert "text" not in d.model_dump()


def test_cp1_channel_edit_narrows_research():
    job = Job(job_id="job_20260101T000000Z_abcd", company="A", status="QUEUED")
    p = Profile()
    assert _channels_for(job, p)["sec_edgar"] is True
    from atlas.v2.models import ResearchPlan
    job.plan = ResearchPlan(field_ids=[], queries=[], channels=["sec_edgar"])
    ch = _channels_for(job, p)
    assert ch["sec_edgar"] is True and ch["own_site"] is False and ch["news_mentions"] is False
