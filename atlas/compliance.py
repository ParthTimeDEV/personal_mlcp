"""Compliance Gate: decides whether a source / URL may be fetched (status, terms, robots.txt, delay).

Never works around a block. Every refusal is recorded as a Refusal with a short reason code.
"""
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
import re
from urllib.parse import unquote, urlsplit

import httpx
import yaml
from pydantic import ValidationError

from atlas.models import GateDecision, Refusal, Source
from atlas.settings import get_settings

USER_AGENT_TEMPLATE = "AtlasCopcoStudentPoC/0.1 (+contact: {email})"
ROBOTS_AGENT = "AtlasCopcoStudentPoC"
ROOT = Path(__file__).resolve().parent.parent
RUNNABLE_STATUSES = {"proposed", "approved"}


def load_register(path: str = "config/sources.yaml") -> list[Source]:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    with open(p, encoding="utf-8") as fh:
        entries = yaml.safe_load(fh) or []
    sources: list[Source] = []
    for entry in entries:
        try:
            sources.append(Source.model_validate(entry))
        except ValidationError as exc:
            raise ValueError(f"invalid source entry '{entry.get('source_id', '?')}': {exc}") from exc
    return sources


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def same_site(url_a: str, url_b: str) -> bool:
    """Same host, ignoring a leading www., or one a subdomain of the other."""
    a, b = _host(url_a).removeprefix("www."), _host(url_b).removeprefix("www.")
    return bool(a) and bool(b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


class RobotRules:
    """robots.txt as RFC 9309 defines it: the group for our agent (else the `*` group), and for each URL the **longest**
    matching Allow or Disallow pattern wins; on a tie Allow wins. `*` and a final `$` work in patterns.
    (Python's own parser takes the first matching rule, which wrongly allows /api/rss/ when `Disallow: /api/` follows
    `Allow: /`.)"""

    def __init__(self, text: str) -> None:
        self._groups: dict[str, list[tuple[bool, str]]] = {}
        self._delays: dict[str, float] = {}
        agents: list[str] = []
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (part.strip() for part in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:
                    agents, in_rules = [], False
                agents.append(value.lower())
                for a in agents:
                    self._groups.setdefault(a, [])
            elif key in ("allow", "disallow") and agents:
                in_rules = True
                if value:  # an empty Disallow allows everything: it adds no rule
                    for a in agents:
                        self._groups[a].append((key == "allow", value))
            elif key == "crawl-delay" and agents:
                in_rules = True
                try:
                    for a in agents:
                        self._delays[a] = float(value)
                except ValueError:
                    pass

    def _group_for(self, agent: str) -> Optional[str]:
        agent = agent.lower()
        named = [a for a in self._groups if a != "*" and a in agent]
        if named:
            return max(named, key=len)
        return "*" if "*" in self._groups else None

    @staticmethod
    def _matches(pattern: str, target: str) -> bool:
        ends = pattern.endswith("$")
        body = unquote(pattern[:-1] if ends else pattern)
        regex = ".*".join(re.escape(part) for part in body.split("*"))
        return re.match(regex + ("$" if ends else ""), unquote(target)) is not None

    def can_fetch(self, agent: str, url: str) -> bool:
        group = self._group_for(agent)
        if group is None:
            return True
        parts = urlsplit(url)
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best_len, allowed = -1, True
        for is_allow, pattern in self._groups[group]:
            if self._matches(pattern, target):
                length = len(pattern)
                if length > best_len or (length == best_len and is_allow):
                    best_len, allowed = length, is_allow
        return allowed

    def crawl_delay(self, agent: str) -> Optional[float]:
        group = self._group_for(agent)
        return self._delays.get(group) if group else None


@dataclass
class _Robots:
    mode: str  # parsed | allow_all | disallow_all | unreachable
    parser: Optional[RobotRules] = None
    crawl_delay: float = 0.0


class ComplianceGate:
    def __init__(self, sources: list[Source], client: "httpx.Client | None" = None,
                 min_delay: float = 3.0, contact_email: Optional[str] = None) -> None:
        email = contact_email if contact_email is not None else get_settings().contact_email
        if not email.strip():
            raise RuntimeError("CONTACT_EMAIL is not set in .env")
        self.user_agent = USER_AGENT_TEMPLATE.format(email=email.strip())
        self.sources = {s.source_id: s for s in sources}
        self.client = client or httpx.Client(headers={"User-Agent": self.user_agent}, timeout=20,
                                             follow_redirects=False)
        self.min_delay = min_delay
        self.refusals: list[Refusal] = []
        self.decisions: list[GateDecision] = []
        self._robots: dict[str, _Robots] = {}  # per run, in memory only
        self._last_request: dict[str, float] = {}
        self._sleep: Callable[[float], None] = time.sleep
        self._now: Callable[[], float] = time.monotonic

    # ---- robots.txt ----

    def _robots_for(self, url: str) -> _Robots:
        parts = urlsplit(url)
        key = f"{parts.scheme}://{parts.netloc}"
        if key in self._robots:
            return self._robots[key]
        try:
            resp = self.client.get(f"{key}/robots.txt", headers={"User-Agent": self.user_agent},
                                   follow_redirects=True)
        except httpx.HTTPError:
            info = _Robots("unreachable")
        else:
            if resp.status_code == 200:
                parser = RobotRules(resp.text)
                info = _Robots("parsed", parser, float(parser.crawl_delay(ROBOTS_AGENT) or 0))
            elif resp.status_code in (404, 410):
                info = _Robots("allow_all")
            elif resp.status_code in (401, 403):
                info = _Robots("disallow_all")
            else:
                info = _Robots("unreachable")
        self._last_request[parts.netloc] = self._now()
        self._robots[key] = info
        return info

    def _verdict(self, url: str) -> str:
        """'ok', 'robots_disallow' or 'robots_unreachable'."""
        info = self._robots_for(url)
        if info.mode == "unreachable":
            return "robots_unreachable"
        if info.mode == "disallow_all":
            return "robots_disallow"
        if info.mode == "parsed" and not info.parser.can_fetch(ROBOTS_AGENT, url):
            return "robots_disallow"
        return "ok"

    def _refuse(self, source_id: str, url: Optional[str], reason: str) -> None:
        self.refusals.append(Refusal(source_id=source_id, url=url, reason=reason))

    # ---- public API ----

    def check_source(self, source: Source) -> GateDecision:
        """Run at the start of every run. Allowed only if every rule passes."""
        reasons: list[str] = []
        if source.status not in RUNNABLE_STATUSES:
            reasons.append("status_blocked")
        if source.vetting_status != "working":
            reasons.append(f"vetting_{source.vetting_status}")
        if source.terms_status == "forbids_automation":
            reasons.append("terms_forbid_automation")
        if not reasons:  # do not even contact a source that is already refused on its record
            listing = source.feed_url if source.access_method == "rss" and source.feed_url else source.url
            verdict = self._verdict(listing)
            if verdict == "robots_unreachable":
                reasons.append("robots_unreachable")
            elif verdict != "ok":
                reasons.append("robots_disallow_listing")
        decision = GateDecision(source_id=source.source_id, allowed=not reasons, reasons=reasons)
        for reason in reasons:
            self._refuse(source.source_id, source.url, reason)
        self.decisions.append(decision)
        return decision

    def can_fetch(self, source: Source, url: str) -> tuple[bool, str]:
        verdict = self._verdict(url)
        if verdict != "ok":
            self._refuse(source.source_id, url, verdict)
            return False, verdict
        return True, "ok"

    def wait(self, source: Source, url: Optional[str] = None) -> None:
        """Polite per-host delay: never below min_delay, and at least any Crawl-delay we know of."""
        target = url or source.url
        parts = urlsplit(target)
        robots = self._robots.get(f"{parts.scheme}://{parts.netloc}")
        delay = max(self.min_delay, robots.crawl_delay if robots else 0.0, source.crawl_delay or 0.0)
        last = self._last_request.get(parts.netloc)
        if last is not None:
            remaining = delay - (self._now() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request[parts.netloc] = self._now()
