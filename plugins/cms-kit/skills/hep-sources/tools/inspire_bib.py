"""INSPIRE provider for general-kit's bibcheck.py (--provider <this file>): records by texkey, arXiv id or DOI, title
and author searches, and the verbatim INSPIRE BibTeX. System Python 3, standard library.
"""
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inspire  # noqa: E402

NAME = "INSPIRE"
FIELDS = "control_number,titles.title,first_author,texkeys,dois.value,arxiv_eprints.value,publication_info.year,earliest_date"
KEY_RE = re.compile(r"[^\s:]+:\d{4}[a-z]{2,3}")


def key_ok(key):
    return bool(KEY_RE.fullmatch(key))


def _record(meta):
    year = next((p["year"] for p in meta.get("publication_info", []) if p.get("year")), None)
    if not year and meta.get("earliest_date"):
        year = int(meta["earliest_date"][:4])
    surname = (meta.get("first_author") or {}).get("last_name") or \
        (meta.get("first_author") or {}).get("full_name", "").split(",")[0]
    return {"id": f"recid:{meta['control_number']}", "key": (meta.get("texkeys") or [""])[0],
            "title": ((meta.get("titles") or [{}])[0]).get("title", ""),
            "surname": re.sub(r"[^a-z-]", "", "".join(c for c in unicodedata.normalize("NFKD", surname.lower())
                                                       if not unicodedata.combining(c))), "year": year,
            "doi": ((meta.get("dois") or [{}])[0]).get("value", "").lower(),
            "eprint": ((meta.get("arxiv_eprints") or [{}])[0]).get("value", "")}


def _query(q, size):
    try:
        d = inspire._get({"q": q, "size": size, "fields": FIELDS})
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RuntimeError(f"INSPIRE unreachable for {q}: {e}")
    return [_record(h["metadata"]) for h in d["hits"]["hits"]], d["hits"]["total"]


def lookup(kind, value):
    """The record with this texkey, eprint or doi; None when there is none or several."""
    q = {"texkey": "texkeys.raw:", "eprint": "arxiv:", "doi": "doi:"}[kind] + \
        (f'"{value}"' if kind == "texkey" else value)
    recs, total = _query(q, 2)
    return recs[0] if total == 1 else None


def search(title, surname, year):
    words = [w for w in re.findall(r"[A-Za-z0-9]+", re.sub(r"\\[a-zA-Z]+|\$", " ", title)) if len(w) > 2][:12]
    if not words:
        return []
    q = " and ".join(f"t {w}" for w in words) + (f" and a {surname}" if surname else "")
    return _query(q, 5)[0]


def bibtex(record):
    url = inspire.API + "/" + record["id"].split(":", 1)[1] + "?format=bibtex"
    wait = 0.5 - (time.monotonic() - inspire._last_call[0])
    if wait > 0:
        time.sleep(wait)
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.read().decode("utf-8").strip()
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"INSPIRE unreachable for {record['id']}: {e}")
    finally:
        inspire._last_call[0] = time.monotonic()
