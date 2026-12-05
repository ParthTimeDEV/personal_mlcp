"""One command: reads the facts chosen so far from the Databricks Volume, re-reads the saved articles (through the compliance gate) for the sentences the rules did not choose, picks 300 at random, shares them out
between the four people and writes tools/label/pool.js (which the labelling page loads by itself).

    python tools/label/build_pool.py [--size 300] [--shared 30] [--seed 7]

Needs the usual .env (everyone on the team has it). Run it once, then commit pool.js. The same seed gives the same pool.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

PEOPLE = ["nikhil", "ragini", "sachi", "parth"]


def collect(storage) -> list[dict]:
    """Every distinct key fact the rules chose (facts/ and output/), with where it came from."""
    seen: dict[str, dict] = {}

    def add(item: dict) -> None:
        for fact in item.get("key_facts", []):
            key = " ".join(fact.lower().split())
            if key and key not in seen:
                seen[key] = {"text": fact.strip(), "source_id": item.get("source_id"), "article_url": item.get("source_url"),
                             "article_title": item.get("title"), "company": item.get("company"),
                             "group": "kept_by_rules", "kept_by_rules": True}

    for source in storage.list_dir("facts"):
        for name in storage.list_dir("facts/" + source):
            for item in storage.read_json("facts/" + source + name):
                add(item)
    for name in storage.list_dir("output"):
        for item in storage.read_json("output/" + name).get("items", []):
            add(item)
    return list(seen.values())


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def read_articles(storage, kept: list[dict], log=print) -> list[dict]:
    """Re-read each article we already collected, through the same compliance gate as the pipeline (robots.txt, 3 s
    delay, identified User-Agent, stop on 429/503), and return every sentence the rules did NOT choose."""
    import httpx
    from atlas import collect as col, compliance, extract

    register = compliance.load_register()
    by_id = {s.source_id: s for s in register}
    gate = compliance.ComplianceGate(register)
    articles: dict[str, dict] = {}
    for source in storage.list_dir("clean"):
        for name in storage.list_dir("clean/" + source):
            for item in storage.read_json("clean/" + source + name):
                articles.setdefault(item["source_url"], item)
    # The pipeline stores long sentences cut at 200 characters with "..." at the end; find each one's full sentence.
    kept_by_url: dict[str, list[dict]] = {}
    for f in kept:
        kept_by_url.setdefault(f["article_url"], []).append(f)
    out: list[dict] = []
    stopped: set[str] = set()
    for n, (url, item) in enumerate(sorted(articles.items()), 1):
        source = by_id.get(item["source_id"])
        if source is None or source.source_id in stopped:
            continue
        try:
            resp = col._fetch(source, url, gate, gate.client, [])
        except col._RateLimited:
            stopped.add(source.source_id)
            log(f"  {source.source_id}: the site asked us to slow down, stopped for this source")
            continue
        if resp is None:
            continue
        text = extract._main_text(col._decode(resp.body, resp.content_type))
        title = _norm(item.get("title") or "")
        mine = kept_by_url.get(url, [])
        for paragraph in text.splitlines():
            for sentence in extract.split_sentences(paragraph):
                sentence = " ".join(sentence.split())
                if not 25 <= len(sentence) <= 400 or sentence.isupper() or _norm(sentence) == title:
                    continue
                clean = extract.scrub(sentence)
                if not clean:
                    continue
                match = next((f for f in mine if _norm(clean).startswith(_norm(f["text"]).rstrip("… ."))), None)
                if match is not None:               # a sentence the rules chose: keep it whole
                    match["text"] = clean
                else:
                    out.append({"text": clean, "source_id": item["source_id"], "article_url": url,
                                "article_title": item.get("title"), "company": item.get("company"),
                                "group": "rejected_by_rules", "kept_by_rules": False})
        if n % 20 == 0:
            log(f"  read {n} of {len(articles)} articles, {len(out)} other sentences so far")
    seen, unique = set(), []
    for f in out:
        if _norm(f["text"]) not in seen:
            seen.add(_norm(f["text"]))
            unique.append(f)
    return unique


def build(kept: list[dict], others: list[dict], size: int = 300, shared: int = 30, seed: int = 7, kept_share: float = 0.5) -> dict:
    """Pick `size` sentences at random (about half the rules chose, half they did not, so we can measure both);
    `shared` go to everybody, the rest are dealt out evenly."""
    rng = random.Random(seed)
    k = sorted(kept, key=lambda f: f["text"]); o = sorted(others, key=lambda f: f["text"])
    rng.shuffle(k); rng.shuffle(o)
    want_k = min(len(k), round(size * kept_share))
    picked = k[:want_k] + o[: size - want_k]
    if len(picked) < size:                       # not enough "others": top up from the rest of the kept ones
        picked += k[want_k: want_k + size - len(picked)]
    rng.shuffle(picked)
    shared = min(shared, len(picked) // 5)
    items = []
    for n, fact in enumerate(picked, 1):
        who = "all" if n <= shared else PEOPLE[(n - shared - 1) % len(PEOPLE)]
        items.append({"id": f"r_{n:04d}", **fact, "rank_by_rules": None, "shared": who == "all", "assigned_to": who})
    digest = hashlib.sha1("".join(i["text"] for i in items).encode()).hexdigest()[:8]
    return {"pool_id": f"pool_{digest}", "created_at": "", "guide_version": 1, "items": items}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=300)
    ap.add_argument("--shared", type=int, default=30)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--refresh", action="store_true", help="read the articles again even if saved sentences exist")
    args = ap.parse_args(argv)
    from datetime import datetime, timezone
    from atlas import storage
    from tools.label.make_pool_js import build as to_js

    kept = collect(storage)
    if not args.refresh and storage.exists("labelling/candidates.json"):
        saved = storage.read_json("labelling/candidates.json")
        kept, others = saved["kept"], saved["others"]
    else:
        print("Reading the saved articles through the compliance gate (about 3 seconds per page)...")
        others = read_articles(storage, kept)
        storage.write_json("labelling/candidates.json", {"kept": kept, "others": others})
    cut = [f for f in kept if f["text"].endswith("…")]
    kept = [f for f in kept if not f["text"].endswith("…")]      # never show a cut-off sentence
    if cut:
        print(f"{len(cut)} chosen sentences could not be found whole on their page and were left out.")
    pool = build(kept, others, args.size, args.shared, args.seed)
    pool["created_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (Path(__file__).with_name("pool.js")).write_text(to_js(pool), encoding="utf-8")
    storage.write_json("labelling/pool_real.json", pool)
    per = {p: sum(1 for i in pool["items"] if i["assigned_to"] in (p, "all")) for p in PEOPLE}
    print(f"{len(kept)} sentences chosen by the rules, {len(others)} others; pool {pool['pool_id']} has {len(pool['items'])}; each person labels {per}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
