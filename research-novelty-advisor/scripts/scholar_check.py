#!/usr/bin/env python3
"""Screen the literature for papers that may already do your idea.

Providers
  openalex  Free, no key, abstracts and citation counts included.   (default)
  serpapi   Real Google Scholar results via the SerpApi service.
            Needs the environment variable SERPAPI_KEY (free tier exists).
  both      Run both.

Google Scholar has no official API and blocks automated access, so this script
never scrapes scholar.google.com. SerpApi is the only route to genuine Google
Scholar results; the report states whether it was used.

Each paper found is scored by "concept coverage": how many of your idea's
concept groups appear in its title and abstract. A group is a set of synonyms
joined with "|", for example  --must "YOLO11|YOLOv11" --must "P2|small-object layer"
--must "LSTM|recurrent" --must "OC-SORT". Coverage is a screening score, not a
verdict: a person (or Claude) must read the top candidates.

Examples
  python scholar_check.py --query "LSTM motion model OC-SORT UAV tracking" \
      --must "LSTM|recurrent" --must "OC-SORT|OCSORT" --must "UAV|drone" \
      --since 2022 --out hits.json
  python scholar_check.py --queries-file queries.json --must "..." --provider both

Standard library only. Exit code 2 means every query failed (usually the network
blocks the provider's domain).
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from math import sqrt

UA = "research-novelty-advisor/1.0 (literature screening script)"
STOP = set("a an and are as at be by for from in into is it of on or that the this to with using based via we our their its".split())


# ---------------------------------------------------------------- http
def http_get_json(url, timeout=30, retries=2):
    last = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} from {urllib.parse.urlparse(url).netloc}"
            deny = e.headers.get("x-deny-reason") if e.headers else None
            if deny:
                last += f" (x-deny-reason: {deny})"
            if e.code == 429 and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"cannot reach {urllib.parse.urlparse(url).netloc}: {e}"
            break
        except json.JSONDecodeError:
            last = f"non-JSON reply from {urllib.parse.urlparse(url).netloc}"
            break
    raise RuntimeError(last)


# ---------------------------------------------------------------- providers
def rebuild_abstract(inv):
    """OpenAlex stores abstracts as {word: [positions]}; rebuild the text."""
    if not inv:
        return ""
    slots = []
    for word, positions in inv.items():
        for p in positions:
            slots.append((p, word))
    return " ".join(w for _, w in sorted(slots))


def parse_openalex(data, query):
    hits = []
    for w in data.get("results", []):
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        hits.append({
            "title": w.get("title") or w.get("display_name") or "",
            "year": w.get("publication_year"),
            "venue": src.get("display_name") or "",
            "issn": src.get("issn_l") or "",
            "url": w.get("doi") or loc.get("landing_page_url") or w.get("id") or "",
            "cited_by": w.get("cited_by_count"),
            "abstract": rebuild_abstract(w.get("abstract_inverted_index")),
            "provider": "openalex",
            "query": query,
        })
    return hits


def openalex_search(query, since, per_query, mailto):
    params = {
        "search": query,
        "per-page": str(per_query),
        "select": "id,doi,title,display_name,publication_year,cited_by_count,primary_location,abstract_inverted_index",
    }
    if since:
        params["filter"] = f"from_publication_date:{since}-01-01"
    if mailto:
        params["mailto"] = mailto
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    return parse_openalex(http_get_json(url), query)


def parse_serpapi(data, query):
    hits = []
    for r in data.get("organic_results", []):
        summary = (r.get("publication_info") or {}).get("summary", "")
        m = re.search(r"\b(19|20)\d{2}\b", summary)
        parts = [p.strip() for p in summary.split(" - ")]
        venue = parts[1] if len(parts) > 1 else ""
        venue = re.sub(r",?\s*(19|20)\d{2}\s*$", "", venue).strip()
        hits.append({
            "title": r.get("title", ""),
            "year": int(m.group(0)) if m else None,
            "venue": venue,
            "issn": "",
            "url": r.get("link", ""),
            "cited_by": ((r.get("inline_links") or {}).get("cited_by") or {}).get("total"),
            "abstract": r.get("snippet", ""),
            "provider": "serpapi",
            "query": query,
        })
    return hits


def serpapi_search(query, since, per_query, key):
    params = {"engine": "google_scholar", "q": query, "num": str(min(per_query, 20)), "api_key": key}
    if since:
        params["as_ylo"] = str(since)
    url = "https://serpapi.com/search.json?" + urllib.parse.urlencode(params)
    data = http_get_json(url)
    if data.get("error"):
        raise RuntimeError(f"SerpApi: {data['error']}")
    return parse_serpapi(data, query)


# ---------------------------------------------------------------- scoring
def alnum(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def parse_groups(must):
    return [[alt.strip() for alt in g.split("|") if alt.strip()] for g in must if g.strip()]


def term_in(term, text_lower, text_norm):
    n = alnum(term)
    if not n:
        return False
    if len(n) >= 4:
        return n in text_norm  # ignores hyphens/spaces: "OC-SORT" matches "OC SORT"
    return re.search(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])", text_lower) is not None


def coverage(text, groups):
    """Return (fraction of groups present, list of groups matched)."""
    if not groups:
        return 0.0, []
    low = (text or "").lower()
    norm = alnum(text)
    matched = [g for g in groups if any(term_in(t, low, norm) for t in g)]
    return len(matched) / len(groups), matched


def tokens(s):
    return [t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in STOP and len(t) > 1]


def cosine(a, b):
    ca, cb = Counter(tokens(a)), Counter(tokens(b))
    if not ca or not cb:
        return 0.0
    dot = sum(ca[t] * cb[t] for t in ca)
    return dot / (sqrt(sum(v * v for v in ca.values())) * sqrt(sum(v * v for v in cb.values())))


def label(cov, n_groups):
    if n_groups >= 3 and cov >= 0.75:
        return "strong-overlap-candidate"
    if cov >= 0.5:
        return "partial-overlap"
    return "low"


def rank(hits, groups, delta_text):
    seen = {}
    for h in hits:
        key = alnum(h["title"]) or h["url"]
        if not key:
            continue
        text = f"{h['title']} {h['abstract']}"
        cov, matched = coverage(text, groups)
        h = dict(h)
        h["coverage"] = round(cov, 2)
        h["matched_groups"] = [" | ".join(g) for g in matched]
        h["similarity"] = round(cosine(text, delta_text), 3) if delta_text else None
        h["flag"] = label(cov, len(groups))
        h["found_by"] = [h.pop("query")]
        h["providers"] = [h.pop("provider")]
        if key in seen:
            s = seen[key]
            s["found_by"] += h["found_by"]
            s["providers"] = sorted(set(s["providers"] + h["providers"]))
            if len(h["abstract"]) > len(s["abstract"]):
                s["abstract"] = h["abstract"]
            if s["cited_by"] is None:
                s["cited_by"] = h["cited_by"]
        else:
            seen[key] = h
    out = list(seen.values())
    out.sort(key=lambda x: (-x["coverage"], -(x["similarity"] or 0), -(x["cited_by"] or 0)))
    return out


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Screen literature for papers that may already do your idea.")
    ap.add_argument("--query", action="append", default=[], help="search query (repeatable)")
    ap.add_argument("--queries-file", help="JSON file with a list of query strings")
    ap.add_argument("--must", action="append", default=[], help='concept group, synonyms joined by "|" (repeatable)')
    ap.add_argument("--delta", default="", help="one-sentence description of your contribution (for the similarity score)")
    ap.add_argument("--provider", choices=["openalex", "serpapi", "both"], default="openalex")
    ap.add_argument("--since", type=int, help="earliest publication year")
    ap.add_argument("--per-query", type=int, default=10)
    ap.add_argument("--top", type=int, default=15, help="candidates to keep")
    ap.add_argument("--mailto", default=os.environ.get("OPENALEX_MAILTO", ""), help="your email for OpenAlex's polite pool")
    ap.add_argument("--sleep", type=float, default=1.0, help="seconds between requests")
    ap.add_argument("--out", help="write JSON here (default: print to stdout)")
    a = ap.parse_args()

    queries = list(a.query)
    if a.queries_file:
        queries += json.loads(open(a.queries_file, encoding="utf-8").read())
    queries = [q for q in dict.fromkeys(queries) if q.strip()]
    if not queries:
        sys.exit("error: give at least one --query or --queries-file")
    groups = parse_groups(a.must)

    providers = ["openalex", "serpapi"] if a.provider == "both" else [a.provider]
    key = os.environ.get("SERPAPI_KEY", "")
    if "serpapi" in providers and not key:
        print("warning: SERPAPI_KEY not set, skipping serpapi (no Google Scholar results)", file=sys.stderr)
        providers.remove("serpapi")
        if not providers:
            sys.exit("error: no usable provider")

    log, hits, ok = [], [], 0
    for q in queries:
        for p in providers:
            entry = {"q": q, "provider": p, "hits": 0, "error": None}
            try:
                got = (openalex_search(q, a.since, a.per_query, a.mailto) if p == "openalex"
                       else serpapi_search(q, a.since, a.per_query, key))
                entry["hits"] = len(got)
                hits += got
                ok += 1
            except RuntimeError as e:
                entry["error"] = str(e)
                print(f"warning: {p}: {e}", file=sys.stderr)
            log.append(entry)
            time.sleep(a.sleep)

    ranked = rank(hits, groups, a.delta)
    result = {
        "providers": providers,
        "google_scholar_direct": any(e["provider"] == "serpapi" and not e["error"] and e["hits"] for e in log),
        "must_terms": [" | ".join(g) for g in groups],
        "queries": log,
        "candidates": ranked[: a.top],
        "note": "Coverage is a screening score. Read the top candidates before judging overlap.",
    }
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
        print(f"wrote {a.out}  ({len(ranked)} unique papers, {ok}/{len(log)} requests ok)", file=sys.stderr)
    else:
        print(text)
    for c in ranked[:8]:
        print(f"  {c['coverage']:.2f} {c['flag']:<24} {c['year']} {c['title'][:90]}", file=sys.stderr)
    if ok == 0:
        sys.exit(2)


if __name__ == "__main__":
    main()
