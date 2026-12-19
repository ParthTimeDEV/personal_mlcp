"""Page reader: fills Document.text so the extract step can find a quote word for word. Owner: Ragini.

Every page goes through the Compliance Gate (robots.txt, a polite wait per site, redirects checked). A blocked site family
is skipped. The text stays in memory only: Document.text is never saved. Only HTML pages are read. For a company's own
website a few pages (about, company, contact) are added as extra documents.
"""
from __future__ import annotations

import logging
import re
from typing import Callable, Optional
from urllib.parse import urlsplit

from atlas.models import make_item_id, utc_now_iso
from atlas.v2.models import Document
from atlas.v2.registry import Registry, default_registry, family

log = logging.getLogger(__name__)
MAX_DOCS = 10          # pages read per job
OWN_SITE_PAGES = 3     # extra pages from the company's own website
MAX_CHARS = 120_000    # text kept per page
_SKIP = {"script", "style", "noscript", "nav", "footer", "header", "form", "svg"}


def page_text(body: bytes) -> str:
    """Visible text of an HTML page; empty when it is not HTML."""
    from atlas import htmlmeta
    doc = htmlmeta.parse(body)
    if doc is None:
        return ""
    for el in list(doc.iter()):
        if isinstance(el.tag, str) and el.tag in _SKIP and el.getparent() is not None:
            el.getparent().remove(el)
    return re.sub(r"\s+", " ", " ".join(doc.itertext())).strip()[:MAX_CHARS]


def read_pages(docs: list[Document], registry: Optional[Registry] = None, *, gate=None,
               max_docs: int = MAX_DOCS) -> list[Document]:
    """Read the text of up to max_docs documents (in place) and return the list, own-site extras included.
    A page that cannot be read keeps text "" and is simply skipped."""
    from atlas import htmlmeta
    from atlas.compliance import ComplianceGate, load_register
    from atlas.profile import subpages
    from atlas.scout.discover import BudgetExhausted, GatedFetcher, RateLimited, probe_source, registered_domain

    registry = registry or default_registry()
    gate = gate or ComplianceGate(load_register())
    fetchers: dict[str, GatedFetcher] = {}
    extra: list[Document] = []
    seen = {d.url for d in docs}
    reads = 0
    stopped: set[str] = set()

    def fetch(url: str):
        host = registered_domain(url)
        if host in stopped:
            return None
        f = fetchers.get(host)
        if f is None:
            f = fetchers[host] = GatedFetcher(gate, probe_source(url, host, "competitor"), budget=OWN_SITE_PAGES + 4)
        try:
            return f.get(url)
        except (RateLimited, BudgetExhausted) as exc:
            log.warning("page reader stopped for %s: %s", host, exc)
            stopped.add(host)
            return None

    for d in list(docs):
        if reads >= max_docs:
            break
        if registry.status(d.url) == "blocked":
            continue
        page = fetch(d.url)
        reads += 1
        if page is None or page.status != 200 or "html" not in page.content_type:
            continue
        d.text = page_text(page.body)
        if d.channel == "own_site":
            tree = htmlmeta.parse(page.body)
            for url in (subpages(tree, page.url, OWN_SITE_PAGES) if tree is not None else []):
                if url in seen or family(url) != family(d.url) or registry.status(url) == "blocked":
                    continue
                seen.add(url)
                sub = fetch(url)
                if sub is None or sub.status != 200 or "html" not in sub.content_type:
                    continue
                extra.append(Document(doc_id=make_item_id(url), url=url, title=f"{d.title} page"[:200],
                                      channel="own_site", retrieved_at=utc_now_iso(), text=page_text(sub.body)))
    return docs + extra
