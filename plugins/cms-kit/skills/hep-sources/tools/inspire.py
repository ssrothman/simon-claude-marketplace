"""Harvest INSPIRE records into a research corpus table (general-kit research skill; columns below).

Usage:
  python3 inspire.py refs   <id> [--corpus PATH]                  # papers cited by the paper
  python3 inspire.py cites  <id> [--since YEAR] [--corpus PATH]   # papers citing the paper
  python3 inspire.py search "<INSPIRE query>" [--sort mostcited|mostrecent] [--size N] [--corpus PATH]
  python3 inspire.py bibtex <id> [<id> ...]   # verbatim INSPIRE BibTeX
An id is an arXiv id, DOI, INSPIRE texkey or record id. Without --corpus, rows are printed (with citation counts)
instead of merged; --corpus creates the file with its header when it is missing or empty.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = "https://inspirehep.net/api/literature"
FIELDS = "control_number,titles.title,arxiv_eprints.value,citation_count"
HEADER = "| recid | arXiv | short title | citations | found-via | tags | verdict | reason | status |"
_last_call = [0.0]


def _get(params):
    # INSPIRE allows 15 requests per 5 s per IP; stay well below it.
    wait = 0.5 - (time.monotonic() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    url = API + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as resp:
        _last_call[0] = time.monotonic()
        return json.load(resp)


def _clean(text):
    return " ".join(text.replace("|", "/").split())


def record_row(meta, via):
    arx = meta.get("arxiv_eprints") or [{}]
    titles = meta.get("titles") or [{}]
    return {"recid": str(meta["control_number"]), "arxiv": arx[0].get("value", ""),
            "title": _clean(titles[0].get("title", ""))[:100], "via": via,
            "cites": meta.get("citation_count", "")}


def unlinked_row(ref, via):
    """Row for a reference INSPIRE could not match to a record."""
    r = ref.get("reference", {})
    title = (r.get("title") or {}).get("title") or " ".join(r.get("misc", []))
    return {"recid": "", "arxiv": r.get("arxiv_eprint", ""),
            "title": _clean(title)[:100] or "(unparsed reference)", "via": via, "cites": ""}


def key(row):
    return row["recid"] or ("arXiv:" + row["arxiv"] if row["arxiv"] else "title:" + row["title"].lower())


def _records(query, size=250, sort="mostrecent"):
    out, page = [], 1
    while True:
        d = _get({"q": query, "size": size, "page": page, "fields": FIELDS, "sort": sort})
        out += [h["metadata"] for h in d["hits"]["hits"]]
        if len(out) >= d["hits"]["total"] or not d["hits"]["hits"]:
            return out
        page += 1


def _recid_of(ident):
    q = id_query(ident)
    hits = _get({"q": q, "fields": "control_number", "size": 2})["hits"]["hits"]
    if len(hits) != 1:
        sys.exit(f"expected one INSPIRE record for {q}, got {len(hits)}")
    return hits[0]["metadata"]["control_number"]


def refs_rows(arxiv):
    recid = _recid_of(arxiv)
    meta = _get({"q": f"recid:{recid}", "fields": "references.record,references.reference"})
    refs = meta["hits"]["hits"][0]["metadata"].get("references", [])
    via = f"ref:{arxiv}"
    rows = [record_row(m, via) for m in _records(f"citedby:recid:{recid}")]
    rows += [unlinked_row(r, via) for r in refs if "record" not in r]
    return rows, len(refs)


def cites_query(recid, since=None):
    # INSPIRE's "de > Y" means from Y+1 on; ">=" includes Y.
    return f"refersto:recid:{recid}" + (f" and de >= {since}" if since else "")


def cites_rows(arxiv, since=None):
    recid = _recid_of(arxiv)
    via = f"cites:{arxiv}" + (f">={since}" if since else "")
    rows = [record_row(m, via) for m in _records(cites_query(recid, since))]
    return rows, len(rows)


def search_rows(query, size, sort="mostrecent"):
    d = _get({"q": query, "size": size, "fields": FIELDS, "sort": sort})
    rows = [record_row(h["metadata"], f"search[{sort}]:{query}") for h in d["hits"]["hits"]]
    return rows, d["hits"]["total"]


def id_query(ident):
    """INSPIRE search query for an arXiv id, DOI, texkey or record id."""
    ident = ident.strip()
    for prefix in ("arXiv:", "arxiv:", "doi:", "https://doi.org/"):
        if ident.startswith(prefix):
            ident = ident[len(prefix):]
    if re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?|[a-z-]+(\.[A-Z]{2})?/\d{7}(v\d+)?", ident):
        return "arxiv:" + re.sub(r"v\d+$", "", ident)
    if ident.startswith("10."):
        return "doi:" + ident
    if ident.isdigit():
        return "recid:" + ident
    if re.fullmatch(r"[^\s:]+:\d{4}[a-z]{2,3}", ident):
        return "texkey:" + ident
    raise ValueError(f"not an arXiv id, DOI, texkey or record id: {ident!r}")


def bibtex(ident):
    """Verbatim INSPIRE BibTeX of exactly one record."""
    q = id_query(ident)
    n = _get({"q": q, "size": 1, "fields": "control_number"})["hits"]["total"]
    if n != 1:
        raise LookupError(f"{q}: {n} INSPIRE records")
    wait = 0.5 - (time.monotonic() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    url = API + "?" + urllib.parse.urlencode({"q": q, "format": "bibtex"})
    with urllib.request.urlopen(url, timeout=60) as resp:
        _last_call[0] = time.monotonic()
        return resp.read().decode("utf-8").strip()


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_corpus(text):
    """(lines, {key: line index}, column names) of a corpus table; the columns come from its header row."""
    lines = text.splitlines()
    cols, index = [], {}
    for i, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        cells = _cells(line)
        if cells[0] == "recid":
            cols = cells
            continue
        if not cols or len(cells) != len(cols) or set(cells[0]) <= {"-", ":"} and cells[0]:
            continue
        row = dict(zip(cols, cells))
        index[key({"recid": row["recid"], "arxiv": row["arXiv"], "title": row["short title"]})] = i
    return lines, index, cols


def merge(text, rows):
    """Append unseen rows; for seen rows add the new found-via tag and refresh the citation count.

    A missing or empty corpus gets the header; a corpus without a citations column keeps its columns.
    Returns (text, n_new)."""
    if not text.strip():
        text = "# Candidate corpus\n\n" + HEADER + "\n|" + "---|" * len(_cells(HEADER)) + "\n"
    lines, index, cols = parse_corpus(text)
    if not cols:
        raise ValueError("corpus has no header row starting with '| recid |'")
    via_i = cols.index("found-via")
    cite_i = cols.index("citations") if "citations" in cols else None
    n_new = 0
    for row in rows:
        k = key(row)
        if k in index:
            cells = lines[index[k]].strip().strip("|").split("|")
            vias = [v.strip() for v in cells[via_i].split(";")]
            if row["via"] not in vias:
                cells[via_i] = " " + "; ".join(vias + [row["via"]]) + " "
            if cite_i is not None and row["cites"] != "":
                cells[cite_i] = f" {row['cites']} "
            lines[index[k]] = "|" + "|".join(cells) + "|"
            continue
        values = {"recid": row["recid"], "arXiv": row["arxiv"], "short title": row["title"],
                  "citations": str(row.get("cites", "")), "found-via": row["via"], "status": "new"}
        lines.append("| " + " | ".join(values.get(c, "") for c in cols) + " |")
        index[k] = len(lines) - 1
        n_new += 1
    return "\n".join(lines) + "\n", n_new


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["refs", "cites", "search", "bibtex"])
    p.add_argument("target", nargs="+")
    p.add_argument("--corpus")
    p.add_argument("--size", type=int, default=50)
    p.add_argument("--sort", choices=["mostrecent", "mostcited"], default="mostrecent")
    p.add_argument("--since", type=int, help="cites: only papers from this year on")
    a = p.parse_args(argv)
    if a.mode == "bibtex":
        failed = 0
        for ident in a.target:
            try:
                print(bibtex(ident) + "\n")
            except (ValueError, LookupError) as e:
                print(f"% {e}", file=sys.stderr)
                failed += 1
        return 1 if failed else 0
    if len(a.target) != 1:
        p.error(f"{a.mode} takes one target")
    target = a.target[0]
    if a.mode == "refs":
        rows, total = refs_rows(target)
    elif a.mode == "cites":
        rows, total = cites_rows(target, a.since)
    else:
        rows, total = search_rows(target, a.size, a.sort)
    if not a.corpus:
        print("| recid | arXiv | title | found-via | citations |")
        for r in rows:
            print(f"| {r['recid']} | {r['arxiv']} | {r['title']} | {r['via']} | {r['cites']} |")
        print(f"hits={total} rows={len(rows)}")
        return
    text = ""
    if os.path.exists(a.corpus):
        with open(a.corpus) as f:
            text = f.read()
    text, n_new = merge(text, rows)
    with open(a.corpus, "w") as f:
        f.write(text)
    print(f"hits={total} rows={len(rows)} new={n_new}")


if __name__ == "__main__":
    sys.exit(main())
