"""Check a BibTeX/biblatex bibliography against the bibliography rules and propose fixes as a patch (bibliography
skill).

Usage:
  python3 bibcheck.py check <refs.bib> [--tex <main.tex> ...] [--online] [--discover] [--provider <module.py>]
                        [--accept <key>=<id> ...] [--retry-after DAYS] [--patch <file>] [--ledger <file>]
  python3 bibcheck.py add <refs.bib> <id> [<id> ...] [--provider <module.py>]

check, offline: unparsable entries, repeated fields, duplicates (same key, DOI or arXiv id; same normalised title is
a warning), eprint without archivePrefix/eprinttype or with a version suffix, a DOI written as a URL, markup in a
title, an empty author name, entries with neither DOI nor eprint, keys the provider would write differently, and with
--tex (\\input/\\include followed, resolved from the main file's directory) cited keys never defined (error) and
entries never cited (warning). Every biblatex cite command is read (\\cite, \\Textcite, \\autocites{a}{b}, ...).
--online: every identifier is resolved and compared with the entry's own title, first author and year (identity):
  the provider (e.g. INSPIRE) by key, eprint and DOI; arXiv and Crossref for identifiers the provider does not know.
  same: the titles have the same words (Greek letters, ± and ∓ count as words) but for at most one, which is a word
  of three letters or more and no particle symbol; same first author; years within 2; neither is an erratum or addendum of the other. different: little title overlap, or another first author and a
  partly different title, or an erratum against an original. Anything else is unsure (a WARN). Only a record that is
  the same work is used for a proposal; `--accept <key>=<id>` treats that one unsure record (of the entry's own
  identifiers, or a search candidate), checked by a human, as the same work. An identifier of a different work is an ERROR and is never fixed
  automatically. A source that cannot be reached is a WARN, and that entry gets no proposal. With a provider, an
  entry is proposed as the provider's verbatim entry under the provider's key; without one, a missing DOI and the
  publication fields come from the DOI's own BibTeX (doi.org), and a missing eprint from arXiv.
--discover: entries without an eprint or DOI are searched for (provider, arXiv, Crossref); a candidate must be the
  same work; an unsure candidate is a WARN naming it (recorded as unsure, so a rerun searches again). An arXiv-only
  entry of type @misc that gets a journal publication is proposed as @article. Every completed search goes to the
  search ledger (JSON, default <refs.bib>.search-ledger.json); one that found nothing is not repeated for the same
  title and authors until --retry-after days (default 180) have passed.
Fields named in `% fix: <field>: <reason>` lines directly above an entry are kept as they are in every proposal.
Entries are merged only when they share an identifier that was checked to be the same work for both.
Proposals (replaced and merged entries, added fields, citation keys renamed in the --tex files) are written as one
unified diff (default <refs.bib>.patch), never applied here; the last output line gives the command that applies it.
Exit status 1 when any ERROR is reported.
add: appends the verbatim entry for each id (a DOI via doi.org, an arXiv id via arxiv.org, any id via the provider)
unless the bibliography already holds that DOI or eprint; a key already taken by another work gets a letter suffix.
Prints the key to cite.

A provider is a Python module with NAME, lookup(kind, value) for kind texkey/eprint/doi returning a record or None,
search(title, surname, year) returning records, bibtex(record) returning the verbatim entry, and key_ok(key); it
raises RuntimeError when its service cannot be reached. A record is a dict with id, key, title, surname, year, doi,
eprint. System Python 3, standard library.
"""
import argparse
import datetime
import difflib
import hashlib
import html
import importlib.util
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

PAUSE = {"export.arxiv.org": 3.0, "arxiv.org": 3.0}  # arXiv asks for one request every 3 s
DEFAULT_PAUSE = 1.0
_last = {}
_cache = {}
STOP = {"the", "of", "in", "and", "a", "an", "at", "with", "for", "on", "to", "by", "from", "as", "its", "via"}
SAME, DIFFERENT, UNSURE = "same", "different", "unsure"
ERRATUM_RE = re.compile(r"^\W*(erratum|errata|corrigendum|addendum|publisher'?s note|retraction|correction to|"
                        r"author correction|comment on|reply to)\b")


GREEK = {chr(c): unicodedata.name(chr(c)).split()[-1].lower() for c in list(range(0x391, 0x3AA)) + list(range(0x3B1, 0x3CA))
         if "LETTER" in unicodedata.name(chr(c), "")}
GREEK.update({c: "lambda" for c, n in GREEK.items() if n == "lamda"})  # Unicode spells it "lamda", LaTeX "lambda"
GREEK.update({"\u00b5": "mu", "\u03d5": "phi", "\u03d1": "theta", "\u03f5": "epsilon"})
# symbols that tell particles apart: kept as words (a Greek letter, a charge), never dropped like other commands
SYMBOL_WORDS = set(GREEK.values()) | {"varphi", "vartheta", "varepsilon", "ell", "pm", "mp", "star"}


class Unreachable(Exception):
    pass


# ---- BibTeX ----

class Entry:
    def __init__(self, type_, key, fields, spans, start, end, text, problems, fixes=()):
        self.type, self.key, self.fields, self.spans = type_, key, fields, spans
        self.start, self.end, self.text, self.problems, self.fixes = start, end, text, problems, set(fixes)

    def get(self, name):
        return self.fields.get(name, "")

    def raw(self, name):
        """The field's value as written, with its delimiters."""
        s, e = self.spans[name]
        return self.text[s - self.start:e - self.start]


def _value(text, i):
    """(value without delimiters, index just after it) of a field value starting at text[i]; '#' joins parts."""
    parts = []
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            return "".join(parts), i
        c = text[i]
        if c in "{\"":
            close = "}" if c == "{" else "\""
            depth, j = 0, i + 1
            while j < len(text):
                ch = text[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}" and (depth > 0 or close != "}"):
                    depth -= 1
                elif ch == close and depth == 0:
                    break
                j += 1
            parts.append(text[i + 1:j])
            i = j + 1
        else:
            m = re.match(r"[^,})#\s]+", text[i:])
            parts.append(m.group(0) if m else "")
            i += len(m.group(0)) if m else 0
        end = i
        while i < len(text) and text[i].isspace():
            i += 1
        if i < len(text) and text[i] == "#":
            i += 1
            continue
        return "".join(parts), end


def _fixes_above(text, start):
    """Field names in the `% fix: <field>: ...` lines directly above position start."""
    lines = text[:start].split("\n")[:-1]
    out = []
    while lines and re.match(r"\s*%\s*fix:", lines[-1]):
        m = re.match(r"\s*%\s*fix:\s*([A-Za-z][\w-]*)\s*:", lines.pop())
        if m:
            out.append(m.group(1).lower())
    return out


def parse_bib(text):
    """Entries of a .bib text (@comment, @string and @preamble skipped)."""
    out = []
    for m in re.finditer(r"@\s*(\w+)\s*([{(])", text):
        type_ = m.group(1).lower()
        if type_ in ("comment", "string", "preamble"):
            continue
        if out and out[-1].start <= m.start() < out[-1].end:
            continue
        close = "}" if m.group(2) == "{" else ")"
        km = re.match(r"\s*([^,\s]+)\s*,", text[m.end():])
        if not km:
            out.append(Entry(type_, "", {}, {}, m.start(), m.end(), text[m.start():m.end()], ["no key"]))
            continue
        key, problems, fields, spans = km.group(1), [], {}, {}
        i = m.end() + km.end()
        while True:
            fm = re.match(r"\s*([A-Za-z][\w:-]*)\s*=\s*", text[i:])
            if not fm:
                break
            name = fm.group(1).lower()
            vstart = i + fm.end()
            value, i = _value(text, vstart)
            if name in fields:
                problems.append(f"field {name} repeated")
            fields[name], spans[name] = value, (vstart, i)
            while i < len(text) and text[i].isspace():
                i += 1
            if i < len(text) and text[i] == ",":
                i += 1
            else:
                break
        while i < len(text) and text[i].isspace():
            i += 1
        if i < len(text) and text[i] == close:
            end = i + 1
        else:
            problems.append("cannot parse the entry past this point: " + " ".join(text[i:i + 40].split()))
            nxt = text.find("\n@", i)
            end = len(text) if nxt < 0 else nxt + 1
        out.append(Entry(type_, key, fields, spans, m.start(), end, text[m.start():end], problems,
                         _fixes_above(text, m.start())))
    return out


def delimit(value):
    return f"\"{value}\"" if "\"" not in value else "{" + value + "}"


def set_fields(text, raw_fields):
    """An entry's text with fields set to the given delimited values: replaced where present, added otherwise."""
    e = parse_bib(text)[0]
    for name in sorted((n for n in raw_fields if n.lower() in e.spans), key=lambda n: -e.spans[n.lower()][0]):
        s, t = e.spans[name.lower()]
        text = text[:s - e.start] + raw_fields[name] + text[t - e.start:]
    new = [f"{n} = {v}" for n, v in raw_fields.items() if n.lower() not in e.spans]
    if new:
        body = text.rstrip()
        close, body = body[-1], body[:-1].rstrip()
        if not body.endswith(","):
            body += ","
        text = body + "".join(f"\n    {f}," for f in new)[:-1] + "\n" + close
    return text


def norm_doi(doi):
    doi = doi.strip()
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi, flags=re.I)
    return doi.lower()


def norm_eprint(eprint):
    return re.sub(r"v\d+$", "", re.sub(r"^arxiv:", "", eprint.strip(), flags=re.I))


def plain(s):
    """Text without markup tags, LaTeX commands, braces, math delimiters and accents."""
    # inside MathML each letter is its own element: join them, so "<mi>p</mi><mi>p</mi>" reads "pp"
    s = re.sub(r"<mml:math[^>]*>(.*?)</mml:math>", lambda m: " " + re.sub(r"<[^>]+>", "", m.group(1)) + " ", s or "", flags=re.S)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    s = "".join(f" {GREEK[c]} " if c in GREEK else c for c in s.replace("$", ""))
    # ± and ∓ survive in every source; + and − do not (INSPIRE's BibTeX drops or mangles them), so they are not words
    s = s.replace("\u00b1", " pm ").replace("\u2213", " mp ")
    s = re.sub(r"\\ast\b|\*", " star ", s)
    s = re.sub(r"\\([a-zA-Z]+)\*?", lambda m: f" {'l' if m.group(1) == 'ell' else m.group(1)} " if m.group(1).lower() in SYMBOL_WORDS else " ", s)
    s = re.sub(r"\\.", " ", s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[{}$]", "", s)


def title_tokens(title):
    return [t for t in re.findall(r"[a-z0-9]+", plain(title).lower()) if t not in STOP]


def surname_key(name):
    return re.sub(r"[^a-z-]", "", plain(name).lower())


def first_surname(author):
    """Lower-case surname of the first author; '' for a collaboration or an empty field."""
    first = re.split(r"\s+and\s+", author.strip(), maxsplit=1)[0] if author.strip() else ""
    first = plain(first).strip()
    if not first or "collaboration" in first.lower():
        return ""
    return surname_key(first.split(",")[0] if "," in first else first.split()[-1])


def year_of(s):
    m = re.search(r"\b(1[89]\d\d|20\d\d)\b", s or "")
    return int(m.group(1)) if m else None


def identity(entry_like, record):
    """(same / different / unsure, reason) of a record against an entry's title, first author and year."""
    et, rt = entry_like.get("title", ""), record.get("title", "")
    el, rl = title_tokens(et), title_tokens(rt)
    if not el or not rl:
        return UNSURE, "no title to compare"
    if bool(ERRATUM_RE.match(plain(et).lower())) != bool(ERRATUM_RE.match(plain(rt).lower())):
        return DIFFERENT, "an erratum or addendum against the original"
    e, r = set(el), set(rl)
    # LaTeX command names are dropped on one side and spelled out ("sqrt(s)", "mu") on the other
    commands = {c.lower() for c in re.findall(r"\\([a-zA-Z]+)", et + " " + rt)} - SYMBOL_WORDS
    e, r = e - commands, r - commands
    for a, b, bl in ((e, r, rl), (r, e, el)):
        # a word written as one on one side and as two or three on the other ("13tev", "wz")
        for t in sorted(a - b):
            for n in (2, 3):
                parts = next((bl[k:k + n] for k in range(len(bl) - n + 1) if "".join(bl[k:k + n]) == t), None)
                if parts:
                    a.discard(t)
                    b.difference_update([p for p in parts if p not in a])
                    break
    if not e or not r:
        return UNSURE, "no title to compare"
    odd = (e - r) | (r - e)
    c, rev = len(e & r) / len(e), len(e & r) / len(r)
    sa, sb = entry_like.get("surname", ""), record.get("surname", "")
    author_differs = bool(sa and sb and sa != sb)
    ya, yb = entry_like.get("year"), record.get("year")
    year_differs = bool(ya and yb and abs(ya - yb) > 2)
    why = (f"title words only in the entry: {' '.join(sorted(e - r)) or '-'}; only in the record: "
           f"{' '.join(sorted(r - e)) or '-'}") + (f"; first author {sa} vs {sb}" if author_differs else "") + \
        (f"; year {ya} vs {yb}" if year_differs else "")
    real_word = lambda t: len(t) > 2 and t.isalpha() and t not in SYMBOL_WORDS  # noqa: E731
    if len(odd) <= 1 and all(real_word(t) for t in odd) and not author_differs and not year_differs:
        return SAME, why
    if (c < 0.5 and rev < 0.5) or (author_differs and c < 0.8):
        return DIFFERENT, why
    return UNSURE, why


def entry_identity(entry):
    return {"title": entry.get("title"), "surname": first_surname(entry.get("author")),
            "year": year_of(entry.get("year") or entry.get("date"))}


def describe(record):
    return f"'{' '.join(plain(record.get('title', '')).split())[:90]}' ({record.get('surname') or '?'} {record.get('year') or '?'})"


# ---- network ----

def _get(url, accept=None):
    """(HTTP status, or 0 on a network error; body bytes)."""
    if (url, accept) in _cache:
        return _cache[(url, accept)]
    host = urllib.parse.urlsplit(url).netloc
    pause = PAUSE.get(host, DEFAULT_PAUSE)
    wait = pause - (time.monotonic() - _last.get(host, -pause))
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": "bibcheck/1.0"}
    if accept:
        headers["Accept"] = accept
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
            out = r.status, r.read()
    except urllib.error.HTTPError as e:
        out = e.code, b""
    except (urllib.error.URLError, OSError) as e:
        out = 0, str(e).encode()
    finally:
        _last[host] = time.monotonic()
    if out[0] in (200, 404):
        _cache[(url, accept)] = out
    return out


ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"


def _arxiv_records(query):
    code, body = _get("https://export.arxiv.org/api/query?" + query)
    if code != 200:
        raise Unreachable(f"arXiv unreachable (HTTP {code})")
    out = []
    for e in ET.fromstring(body).findall(f"{ATOM}entry"):
        ident = (e.findtext(f"{ATOM}id") or "").rsplit("/abs/", 1)[-1]
        if not ident or ident.startswith("http"):
            continue
        authors = [a.findtext(f"{ATOM}name") or "" for a in e.findall(f"{ATOM}author")]
        prim = e.find(f"{ARXIV_NS}primary_category")
        out.append({"id": "arXiv:" + norm_eprint(ident), "key": "", "title": " ".join((e.findtext(f"{ATOM}title") or "").split()),
                    "surname": "" if not authors or _collaboration(authors) else first_surname(authors[0]), "year": year_of(e.findtext(f"{ATOM}published")),
                    "doi": (e.findtext(f"{ARXIV_NS}doi") or "").strip(), "eprint": norm_eprint(ident),
                    "primary": prim.get("term") if prim is not None else ""})
    return out


def _collaboration(authors):
    """arXiv lists collaborations as "CMS", "The CDF", "D0 Collaborations": no first author to compare."""
    a = authors[0].strip()
    return a.isupper() or a.lower().startswith("the ") or any("collaboration" in x.lower() for x in authors[:2])


def arxiv_record(eprint):
    recs = _arxiv_records(urllib.parse.urlencode({"id_list": norm_eprint(eprint)}))
    return recs[0] if recs else None


def arxiv_search(title, surname):
    """arXiv records by title words, first with the first author, then without (a generator: stop when found)."""
    words = sorted(set(title_tokens(title)), key=len, reverse=True)[:6]
    if not words:
        return
    # collaboration papers are listed under the collaboration on arXiv, so a search by first author can miss them
    for authors in ([f"au:{surname}"], []) if surname else ([],):
        q = " AND ".join([f"ti:{w}" for w in words] + authors)
        yield from _arxiv_records(urllib.parse.urlencode({"search_query": q, "max_results": 5}))


def _crossref_record(item):
    authors = item.get("author") or [{}]
    issued = (item.get("issued") or {}).get("date-parts") or [[None]]
    return {"id": "doi:" + norm_doi(item.get("DOI", "")), "key": "", "title": " ".join((item.get("title") or [""])[0].split()),
            "surname": "" if "collaboration" in (authors[0].get("family", "") + authors[0].get("name", "")).lower()
            else surname_key(authors[0].get("family", "")), "year": issued[0][0],
            "doi": norm_doi(item.get("DOI", "")), "eprint": "", "type": item.get("type", "")}


def crossref_record(doi):
    """The Crossref record of a DOI; None when Crossref does not know it."""
    code, body = _get("https://api.crossref.org/works/" + urllib.parse.quote(norm_doi(doi), safe="/()"))
    if code == 404:
        return None
    if code != 200:
        raise Unreachable(f"Crossref unreachable (HTTP {code})")
    return _crossref_record(json.loads(body)["message"])


def doi_registered(doi):
    """True or False from the DOI handle system; None when it cannot be reached."""
    code, body = _get("https://doi.org/api/handles/" + urllib.parse.quote(norm_doi(doi), safe="/()"))
    if code not in (200, 404):
        return None
    return json.loads(body or b"{}").get("responseCode") == 1


def crossref_search(title, surname):
    q = {"query.bibliographic": plain(title), "rows": 5, "select": "DOI,title,author,issued,type"}
    if surname:
        q["query.author"] = surname
    code, body = _get("https://api.crossref.org/works?" + urllib.parse.urlencode(q))
    if code != 200:
        raise Unreachable(f"Crossref unreachable (HTTP {code})")
    return [_crossref_record(i) for i in json.loads(body)["message"].get("items", [])]


def doi_bibtex(doi):
    code, body = _get("https://doi.org/" + urllib.parse.quote(norm_doi(doi), safe="/()"), accept="application/x-bibtex")
    if code not in (200, 404):
        raise Unreachable(f"doi.org unreachable (HTTP {code})")
    text = body.decode("utf-8", errors="replace").strip() if code == 200 else ""
    return html.unescape(text) if text.startswith("@") else ""


def _provider(fn, *args):
    try:
        return fn(*args)
    except (RuntimeError, OSError, ValueError) as x:
        raise Unreachable(str(x))


# ---- tex ----

CITE_CMD_RE = re.compile(r"\\([a-zA-Z]*[cC]ite[a-zA-Z]*|nocite)\*?")
NOT_CITES = {"citestyle", "citesetup", "declarecitecommand", "declaremulticitecommand"}
INPUT_RE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}")


def _group_end(text, i):
    """Index after the bracket group opening at text[i]."""
    close = {"{": "}", "[": "]", "(": ")"}[text[i]]
    depth, j = 0, i
    while j < len(text):
        if text[j] == text[i]:
            depth += 1
        elif text[j] == close:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return len(text)


def cite_groups(text):
    """(start, end) of every key group {...} of every cite command (all groups of the multicite \\...cites forms)."""
    out = []
    for m in CITE_CMD_RE.finditer(text):
        name = m.group(1)
        if name.lower() in NOT_CITES:
            continue
        multi, i = name.lower().endswith("cites"), m.end()
        while True:
            while i < len(text) and text[i] in " \t\n":
                i += 1
            if i < len(text) and text[i] in "[(":
                i = _group_end(text, i)
            elif i < len(text) and text[i] == "{":
                j = _group_end(text, i)
                out.append((i + 1, j - 1))
                i = j
                if not multi:
                    break
            else:
                break
    return out


def strip_tex_comments(text):
    return re.sub(r"(?<!\\)%.*", "", text)


def tex_files(mains):
    """The given .tex files and those they \\input or \\include (resolved from the first main file's directory)."""
    out, todo = [], list(mains)
    base = os.path.dirname(mains[0])
    while todo:
        path = todo.pop(0)
        if path in out or not os.path.isfile(path):
            continue
        out.append(path)
        for name in INPUT_RE.findall(strip_tex_comments(_read(path))):
            for cand in (os.path.join(base, name.strip()), os.path.join(base, name.strip() + ".tex")):
                if os.path.isfile(cand):
                    todo.append(os.path.normpath(cand))
                    break
    return out


def cited_keys(text):
    text = strip_tex_comments(text)
    return [k.strip() for s, e in cite_groups(text) for k in text[s:e].split(",") if k.strip()]


def rename_cites(text, renames):
    """text with citation keys renamed (a key cited twice in one group after renaming is kept once)."""
    for s, e in reversed(cite_groups(text)):
        keys = [renames.get(k.strip(), k.strip()) for k in text[s:e].split(",") if k.strip()]
        if any(k.strip() in renames for k in text[s:e].split(",")):
            text = text[:s] + ",".join(dict.fromkeys(keys)) + text[e:]
    return text


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


# ---- ledger ----

def fingerprint(entry):
    basis = " ".join(title_tokens(entry.get("title"))) + "|" + first_surname(entry.get("author"))
    return hashlib.sha256(basis.encode()).hexdigest()[:16]


class Ledger:
    def __init__(self, path, retry_after, today):
        self.path, self.retry_after, self.today = path, retry_after, today
        self.data = json.loads(_read(path)) if path and os.path.exists(path) else {"version": 1, "entries": {}}

    def skip(self, entry, what):
        """The earlier search that makes this one unnecessary, or None."""
        rec = self.data["entries"].get(entry.key, {})
        if rec.get("fingerprint") != fingerprint(entry):
            return None
        for s in reversed(rec.get("searches", [])):
            if s["what"] != what:
                continue
            if s["result"] == "not found":
                age = (self.today - datetime.date.fromisoformat(s["date"])).days
                return s if age < self.retry_after else None
            return None
        return None

    def record(self, entry, what, sources, result):
        rec = self.data["entries"].setdefault(entry.key, {"fingerprint": fingerprint(entry), "searches": []})
        if rec["fingerprint"] != fingerprint(entry):
            rec["fingerprint"], rec["searches"] = fingerprint(entry), []
        rec["searches"].append({"what": what, "date": self.today.isoformat(), "sources": sources, "result": result})

    def save(self):
        if self.path:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1, sort_keys=True)
                f.write("\n")


# ---- checks ----

class Report:
    def __init__(self):
        self.lines, self.errors = [], 0

    def add(self, level, key, msg):
        self.errors += level == "ERROR"
        self.lines.append(f"{level:8} {key}: {msg}")


def offline_checks(entries, provider, report):
    """Returns the keys defined more than once."""
    by = {}
    for e in entries:
        for p in e.problems:
            report.add("ERROR", e.key or f"@{e.type} at char {e.start}", p)
        for kind, value in (("key", e.key), ("doi", norm_doi(e.get("doi"))), ("eprint", norm_eprint(e.get("eprint"))),
                            ("title", " ".join(title_tokens(e.get("title"))))):
            if value:
                by.setdefault((kind, value), []).append(e)
        if e.get("eprint"):
            if not (e.get("archiveprefix") or e.get("eprinttype")):
                report.add("WARN", e.key, "eprint without archivePrefix/eprinttype")
            if re.search(r"v\d+$", e.get("eprint")):
                report.add("WARN", e.key, f"eprint {e.get('eprint')} has a version suffix")
        if re.match(r"\s*(https?:|doi:)", e.get("doi"), re.I):
            report.add("WARN", e.key, f"doi {e.get('doi')} is written as a URL: write the bare DOI")
        if re.search(r"<\s*/?\s*[a-zA-Z][\w:]*[^>]*>", e.get("title")):
            report.add("WARN", e.key, "the title contains markup tags (e.g. MathML from doi.org): rewrite it in LaTeX as an explained fix")
        if e.get("author") and any(not a.strip() for a in re.split(r"\s+and\s+", " " + e.get("author") + " ")):
            report.add("WARN", e.key, "the author list contains an empty name")
        if not e.get("doi") and not e.get("eprint"):
            report.add("WARN", e.key, "neither doi nor eprint")
        if provider and e.key and not provider.key_ok(e.key):
            report.add("WARN", e.key, f"key not in {provider.NAME} format")
    for (kind, value), group in by.items():
        if len(group) > 1:
            level = "WARN" if kind == "title" else "ERROR"
            report.add(level, group[0].key, f"same {kind} as {', '.join(g.key for g in group[1:])}")
    return {v for (k, v), g in by.items() if k == "key" and len(g) > 1}


def tex_checks(entries, texs, report):
    keys = {e.key for e in entries}
    cited = []
    for t in texs:
        cited += cited_keys(_read(t))
    for k in dict.fromkeys(cited):
        if k != "*" and k not in keys:
            report.add("ERROR", k, "cited but not defined")
    if "*" not in cited:
        for e in entries:
            if e.key not in cited:
                report.add("WARN", e.key, "never cited")


class Plan:
    """Proposals per entry (by position): replacement text, fields to set, new key, identifiers checked as this work."""

    def __init__(self, entries):
        self.entries = entries
        self.replace, self.fields, self.newkey, self.notes, self.verified = {}, {}, {}, {}, {}
        self.erroneous, self.accepted, self.newtype = set(), set(), {}

    def note(self, i, text):
        self.notes[i] = (self.notes[i] + "; " if i in self.notes else "") + text

    def propose_replace(self, i, text, new_key, note):
        self.replace[i], self.newkey[i] = text, new_key
        self.note(i, note)

    def propose_fields(self, i, fields, note):
        fields = {n: v for n, v in fields.items() if n.lower() not in self.entries[i].fixes}
        if fields:
            self.fields.setdefault(i, {}).update(fields)
            self.note(i, note)

    def text(self, i):
        e = self.entries[i]
        text = self.replace.get(i, e.text)
        if text and self.fields.get(i):
            text = set_fields(text, {n: delimit(v) for n, v in self.fields[i].items()})
        if text and i in self.newtype:
            text = re.sub(r"^@\s*\w+", "@" + self.newtype[i], text, count=1)
        return text

    def key(self, i):
        return self.newkey.get(i, self.entries[i].key)

    def drop(self, i):
        for d in (self.replace, self.fields, self.newkey, self.notes, self.newtype):
            d.pop(i, None)


def verify(ids, rec, kinds=("record", "doi", "eprint")):
    """Add a record's identifiers (of the given kinds) to the identifiers checked as the entry's work."""
    for kind, value in (("record", rec["id"]), ("doi", norm_doi(rec.get("doi", ""))), ("eprint", norm_eprint(rec.get("eprint", "")))):
        if kind in kinds and value:
            ids.add((kind, value))


# what a record found at a registry confirms: arXiv the eprint, Crossref the DOI (a provider links all of them)
CONFIRMS = {"arXiv": ("eprint",), "Crossref": ("doi",)}


def resolve(entry, provider, report, accepted):
    """Records of the entry's identifiers with their verdicts: (list of (source, record, verdict), errors, complete)."""
    ident = entry_identity(entry)
    found, errors, complete = [], 0, True
    lookups = []
    if provider:
        for kind, value in (("texkey", entry.key if provider.key_ok(entry.key) else ""),
                            ("eprint", norm_eprint(entry.get("eprint"))), ("doi", norm_doi(entry.get("doi")))):
            if value:
                lookups.append((f"{provider.NAME} {kind}", kind, value, lambda k=kind, v=value: _provider(provider.lookup, k, v)))
    for name, kind, value, fn in lookups:
        try:
            rec = fn()
        except Unreachable as x:
            report.add("WARN", entry.key, f"{x}: {kind} {value} not checked")
            complete = False
            continue
        if rec:
            found.append((name, kind, rec))
    by_provider = {k for _, k, _ in found}
    # identifiers the provider does not know are checked at their registries
    is_arxiv = (entry.get("archiveprefix") or entry.get("eprinttype") or "arxiv").lower() == "arxiv"
    if entry.get("eprint") and is_arxiv and "eprint" not in by_provider:
        try:
            rec = arxiv_record(entry.get("eprint"))
            if rec:
                found.append(("arXiv", "eprint", rec))
            else:
                report.add("ERROR", entry.key, f"eprint {entry.get('eprint')} is not on arXiv")
                errors += 1
        except Unreachable as x:
            report.add("WARN", entry.key, f"{x}: eprint {entry.get('eprint')} not checked")
            complete = False
    if entry.get("doi") and "doi" not in by_provider:
        try:
            rec = crossref_record(entry.get("doi"))
            if rec:
                found.append(("Crossref", "doi", rec))
            else:
                reg = doi_registered(entry.get("doi"))
                if reg is False:
                    report.add("ERROR", entry.key, f"DOI {entry.get('doi')} is not registered (doi.org)")
                    errors += 1
                elif reg is None:
                    report.add("WARN", entry.key, f"doi.org unreachable: DOI {entry.get('doi')} not checked")
                    complete = False
        except Unreachable as x:
            report.add("WARN", entry.key, f"{x}: doi {entry.get('doi')} not checked")
            complete = False
    out = []
    for src, kind, rec in found:
        verdict, why = identity(ident, rec)
        value = {"texkey": entry.key, "eprint": entry.get("eprint"), "doi": entry.get("doi")}[kind]
        if verdict == DIFFERENT:
            report.add("ERROR", entry.key, f"{kind} {value} belongs to a different work: {describe(rec)} [{src}; {why}]")
            errors += 1
        elif verdict == UNSURE and (entry.key, rec["id"]) in accepted:
            report.add("INFO", entry.key, f"{src} record {describe(rec)} accepted as this work by hand ({why})")
            verdict = SAME
        elif verdict == UNSURE:
            report.add("WARN", entry.key, f"{src} record {describe(rec)} for {kind} {value} may not be this work ({why}): "
                       f"check it, then rerun with --accept {entry.key}={rec['id']} if it is")
        out.append((src, rec, verdict))
    ids = {r["id"] for s, r, _ in out if provider and s.startswith(provider.NAME)}
    if len(ids) > 1:
        report.add("ERROR", entry.key, f"its identifiers lead to different {provider.NAME} records: {', '.join(sorted(ids))}")
        errors += 1
    return out, errors, complete


def candidate_note(found):
    good = [r for s, r, v in found if v == SAME]
    if good:
        r = good[0]
        return f"the work itself appears to be {r.get('key') or r['id']} {describe(r)}" + \
               (f", DOI {r['doi']}" if r.get("doi") else "") + (f", arXiv {r['eprint']}" if r.get("eprint") else "") + \
               ": verify, then fix the entry by hand"
    return "verify the entry's identifiers by hand"


def search(entry, what, ledger, report, finder, sources, accepted=frozenset()):
    """Run finder() unless the ledger says not to; record a completed search. Returns the found record or None (an
    unsure candidate counts only when (entry key, its id) is in accepted)."""
    prior = ledger.skip(entry, what)
    if prior:
        report.add("INFO", entry.key, f"{what} search skipped: {prior['result']} on {prior['date']} ({', '.join(prior['sources'])})")
        return None
    ident = entry_identity(entry)
    unsure = None
    try:
        for rec in finder():
            verdict, why = identity(ident, rec) if rec else (DIFFERENT, "")
            if verdict == SAME:
                ledger.record(entry, what, sources, f"found {rec['id']}")
                return rec
            if verdict == UNSURE and (entry.key, rec["id"]) in accepted:
                report.add("INFO", entry.key, f"{what} search candidate {rec['id']} {describe(rec)} accepted as this work by hand ({why})")
                ledger.record(entry, what, sources, f"found {rec['id']} (accepted)")
                return rec
            if verdict == UNSURE and unsure is None:
                unsure = (rec, why)
    except Unreachable as x:
        report.add("WARN", entry.key, f"{x}: {what} search not made")
        return None
    if unsure:
        rec, why = unsure
        # not "not found": a rerun searches again
        ledger.record(entry, what, sources, f"unsure {rec['id']}")
        report.add("WARN", entry.key, f"{what} search candidate {rec['id']} {describe(rec)} may be this work ({why}): "
                   f"check it, then rerun with --accept {entry.key}={rec['id']} if it is")
        return None
    ledger.record(entry, what, sources, "not found")
    report.add("INFO", entry.key, f"{what} search found nothing ({', '.join(sources)}); recorded in the ledger")
    return None


def online_checks(plan, provider, report, ledger, discover, accepted, blocked):
    plan.accepted = accepted
    for i, e in enumerate(plan.entries):
        if not e.key or e.problems:
            continue
        found, errors, complete = resolve(e, provider, report, accepted)
        ids = plan.verified.setdefault(i, set())
        for src, rec, v in found:
            if v == SAME:
                verify(ids, rec, CONFIRMS.get(src, ("record", "doi", "eprint")))
        if errors:
            plan.erroneous.add(i)
            report.add("INFO", e.key, candidate_note(found))
            if discover and complete and not provider and e.get("doi"):
                _discover_doi(plan, i, ledger, report, suggest_only=True)
            continue
        if not complete or e.key in blocked:
            continue
        if any(v != SAME for _, _, v in found):
            continue
        year = entry_identity(e)["year"]
        if provider:
            prov = next((r for s, r, v in found if s.startswith(provider.NAME)), None)
            if prov is None and discover:
                prov = search(e, "record", ledger, report, lambda: _provider(provider.search, e.get("title"),
                                                                            first_surname(e.get("author")), year), [provider.NAME], accepted)
                if prov:
                    verify(ids, prov)
            if prov is None:
                report.add("WARN", e.key, f"no {provider.NAME} record found")
                continue
            try:
                text = _provider(provider.bibtex, prov)
            except Unreachable as x:
                report.add("WARN", e.key, f"{x}: no entry fetched")
                continue
            new = parse_bib(text)
            if not new:
                report.add("WARN", e.key, f"{provider.NAME} returned no entry for {prov['id']}")
                continue
            kept = {f: e.raw(f) for f in e.fixes if f in e.spans}
            if kept:
                text = set_fields(text, kept)
            if " ".join(text.split()) != " ".join(e.text.split()):
                plan.propose_replace(i, text, new[0].key or e.key, f"replaced by the verbatim {provider.NAME} entry {new[0].key}"
                                     + (f" (kept the fixed {', '.join(sorted(kept))})" if kept else ""))
                if "title" not in e.fixes and e.get("title").count("$") > new[0].get("title").count("$"):
                    report.add("WARN", e.key, f"the {provider.NAME} title drops math markup the current title has: after "
                               "applying the patch, restore it with a `% fix: title: <reason>` line above the entry")
            if discover and not prov.get("eprint") and not e.get("eprint"):
                _discover_eprint(plan, i, ledger, report, suggest_only=True)
            if discover and not prov.get("doi") and not e.get("doi"):
                _discover_doi(plan, i, ledger, report, suggest_only=True)
            continue
        arxiv = next((r for s, r, v in found if s == "arXiv"), None)
        crossref = next((r for s, r, v in found if s == "Crossref"), None)
        if discover and not e.get("eprint"):
            _discover_eprint(plan, i, ledger, report, suggest_only=False)
        if not e.get("doi") and (discover or arxiv):
            _discover_doi(plan, i, ledger, report, suggest_only=False, arxiv_doi=(arxiv or {}).get("doi", ""),
                          searching=discover)
        elif e.get("doi") and not e.get("journal") and crossref and crossref.get("type") == "journal-article":
            _publication(plan, i, report, e.get("doi"), crossref, add_doi=False)


def _discover_eprint(plan, i, ledger, report, suggest_only):
    e = plan.entries[i]
    rec = search(e, "eprint", ledger, report, lambda: arxiv_search(e.get("title"), first_surname(e.get("author"))), ["arXiv"],
                 plan.accepted)
    if not rec:
        return
    if suggest_only:
        report.add("SUGGEST", e.key, f"arXiv {rec['eprint']} is this work {describe(rec)}: verify and add it by hand")
        return
    verify(plan.verified[i], rec, ("eprint",))
    fields = {"eprint": rec["eprint"], "archivePrefix": "arXiv"}
    if rec.get("primary"):
        fields["primaryClass"] = rec["primary"]
    plan.propose_fields(i, fields, f"eprint {rec['eprint']} found on arXiv {describe(rec)}")


def _discover_doi(plan, i, ledger, report, suggest_only, arxiv_doi="", searching=True):
    """A DOI for an entry without one: the arXiv record's journal DOI, else a Crossref search (a publication)."""
    e = plan.entries[i]
    ident = entry_identity(e)
    rec = None
    if arxiv_doi:
        try:
            cr = crossref_record(arxiv_doi)
        except Unreachable as x:
            report.add("WARN", e.key, f"{x}: DOI {arxiv_doi} from arXiv not checked")
            return
        if cr and identity(ident, cr)[0] == SAME:
            rec = cr
    if rec is None and searching:
        rec = search(e, "doi", ledger, report, lambda: [r for r in crossref_search(e.get("title"), first_surname(e.get("author")))
                                                        if r.get("type") in ("journal-article", "proceedings-article", "book-chapter", "book")],
                     ["Crossref"], plan.accepted)
    if not rec:
        return
    if suggest_only:
        report.add("SUGGEST", e.key, f"DOI {rec['doi']} is this work {describe(rec)}: verify and add it by hand")
        return
    _publication(plan, i, report, arxiv_doi if norm_doi(arxiv_doi) == rec["doi"] else rec["doi"], rec, add_doi=True)


def _publication(plan, i, report, doi, rec, add_doi):
    """Propose the DOI (when add_doi) and the publication fields from the DOI's own BibTeX."""
    e = plan.entries[i]
    try:
        pub = parse_bib(doi_bibtex(doi))
    except Unreachable as x:
        report.add("WARN", e.key, f"{x}: publication of {doi} not fetched")
        return
    verify(plan.verified[i], rec, ("doi",))
    fields = {"doi": doi} if add_doi else {}
    if pub:
        for name in ("journal", "volume", "number", "pages", "year"):
            if pub[0].get(name):
                fields[name] = pub[0].get(name).replace("\u2013", "--")
    if fields:
        plan.propose_fields(i, fields, (f"DOI {doi} " if add_doi else "publication of ") + describe(rec)
                            + (" with its publication fields (doi.org)" if pub else ""))
        # biblatex prints no journal, volume or pages for these types
        if pub and pub[0].type == "article" and e.type in ("misc", "unpublished", "online") and i in plan.notes:
            plan.newtype[i] = "article"
            plan.note(i, f"type @{e.type} -> @article")


def merge_duplicates(plan, report, blocked):
    """Entries sharing an identifier checked as the work of both are merged into the first; returns key renames."""
    keep_of, first = {}, {}
    for i, e in enumerate(plan.entries):
        if not plan.text(i):
            continue
        hit = next((first[x] for x in sorted(plan.verified.get(i, ())) if x in first), None)
        if hit is not None and not {e.key, plan.entries[hit].key} & blocked and not {i, hit} & plan.erroneous:
            keep_of[i] = hit
            plan.drop(i)
            plan.replace[i] = ""
            plan.note(i, f"merged into {plan.key(hit)} (same work: {', '.join(sorted(v for _, v in plan.verified[i] & plan.verified[hit]))})")
            continue
        for x in plan.verified.get(i, ()):
            first.setdefault(x, i)
    final = {}
    # keys that stay are taken first, so a rename onto one of them is the proposal dropped
    for i in sorted((i for i in range(len(plan.entries)) if i not in keep_of), key=lambda i: plan.key(i) != plan.entries[i].key):
        k = plan.key(i)
        if k in final and plan.key(i) != plan.entries[i].key:
            report.add("ERROR", plan.entries[i].key, f"would be renamed to {k}, the key of {plan.entries[final[k]].key}, "
                       "without being checked as the same work: proposal dropped")
            plan.drop(i)
            k = plan.entries[i].key
        final.setdefault(k, i)
    renames = {}
    for i, e in enumerate(plan.entries):
        new = plan.key(keep_of[i]) if i in keep_of else plan.key(i)
        if new != e.key:
            renames[e.key] = new
    return renames


def _diff(path, old, new):
    lines = list(difflib.unified_diff(old.splitlines(True), new.splitlines(True), path, path))
    return "".join(l if l.endswith("\n") else l + "\n\\ No newline at end of file\n" for l in lines)


def build_patch(bib_path, bib_text, plan, texs, renames):
    """(unified diff of the bibliography and the .tex files after the plan, the directory to apply it in)."""
    out, pos = [], 0
    for i, e in enumerate(plan.entries):
        text = plan.text(i)
        gap = bib_text[pos:e.start]
        if text == "":
            # the deleted entry's `% fix:` lines go with it, or they would apply to the next entry
            gap = re.sub(r"(?:[ \t]*%\s*fix:[^\n]*\n)+\Z", "", gap)
        out.append(gap)
        out.append(text)
        pos = e.end
        if text == "":
            pos += len(re.match(r"\s*", bib_text[pos:]).group(0))
            if pos == len(bib_text) and out[-2].endswith("\n\n"):
                out[-2] = out[-2].rstrip("\n") + "\n"
    out.append(bib_text[pos:])
    diffs = [(bib_path, bib_text, "".join(out))]
    if renames:
        for t in texs:
            old = _read(t)
            diffs.append((t, old, rename_cites(old, renames)))
    changed = [(os.path.abspath(p), old, new) for p, old, new in diffs if old != new]
    if not changed:
        return "", ""
    # GNU patch refuses absolute paths and '..', so paths are relative to the directory the patch is applied in
    root = os.path.commonpath([os.path.dirname(p) for p, _, _ in changed])
    return "".join(_diff(os.path.relpath(p, root), old, new) for p, old, new in changed), root


def load_provider(path):
    if not path:
        return None
    spec = importlib.util.spec_from_file_location("bib_provider", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd_check(a, today=None):
    provider = load_provider(a.provider)
    bib_text = _read(a.bib)
    entries = parse_bib(bib_text)
    report, plan = Report(), Plan(entries)
    blocked = offline_checks(entries, provider, report)
    texs = tex_files(a.tex) if a.tex else []
    if texs:
        tex_checks(entries, texs, report)
    ledger = Ledger(a.ledger or a.bib + ".search-ledger.json", a.retry_after, today or datetime.date.today())
    if a.online or a.discover:
        online_checks(plan, provider, report, ledger, a.discover, {tuple(x.split("=", 1)) for x in a.accept or ()}, blocked)
        ledger.save()
    renames = merge_duplicates(plan, report, blocked)
    for i, note in plan.notes.items():
        report.add("PROPOSE", entries[i].key, note)
    patch, root = build_patch(a.bib, bib_text, plan, texs, renames)
    patch_path = a.patch or a.bib + ".patch"
    if patch:
        with open(patch_path, "w", encoding="utf-8") as f:
            f.write(patch)
    elif os.path.exists(patch_path):
        os.remove(patch_path)
    for line in report.lines:
        print(line)
    print(f"entries={len(entries)} errors={report.errors} proposals={len(plan.notes)}"
          + (f" patch={patch_path}" if patch else " patch=none"))
    if patch:
        print(f"apply with: cd {root} && patch -p0 < {os.path.abspath(patch_path)}")
    return 1 if report.errors else 0


def _with_key(text, key):
    return re.sub(r"(@\s*\w+\s*[{(]\s*)[^,\s]+", lambda m: m.group(1) + key, text, count=1)


def cmd_add(a):
    provider = load_provider(a.provider)
    text = _read(a.bib) if os.path.exists(a.bib) else ""
    entries = parse_bib(text)
    failed = 0
    for ident in a.ids:
        try:
            if provider:
                kind = "eprint" if re.match(r"^(arxiv:)?(\d{4}\.\d{4,5}|[a-z-]+(\.[A-Z]{2})?/\d{7})(v\d+)?$", ident, re.I) else \
                       ("doi" if norm_doi(ident).startswith("10.") else "texkey")
                rec = _provider(provider.lookup, kind, norm_eprint(ident) if kind == "eprint" else
                                (norm_doi(ident) if kind == "doi" else ident))
                new = _provider(provider.bibtex, rec) if rec else ""
            elif norm_doi(ident).startswith("10."):
                new = doi_bibtex(ident)
            else:
                code, body = _get(f"https://arxiv.org/bibtex/{norm_eprint(ident)}")
                if code not in (200, 404):
                    raise Unreachable(f"arXiv unreachable (HTTP {code})")
                new = body.decode("utf-8", errors="replace").strip() if code == 200 else ""
        except Unreachable as x:
            print(f"FAILED   {ident}: {x}")
            failed += 1
            continue
        parsed = parse_bib(new)
        if not parsed:
            print(f"FAILED   {ident}: no entry found")
            failed += 1
            continue
        n = parsed[0]
        dup = next((e for e in entries if (n.get("doi") and norm_doi(e.get("doi")) == norm_doi(n.get("doi")))
                    or (n.get("eprint") and norm_eprint(e.get("eprint")) == norm_eprint(n.get("eprint")))), None)
        if dup:
            print(f"EXISTS   {ident}: cite {dup.key}")
            continue
        key, taken = n.key, {e.key for e in entries}
        if key in taken:
            key = next(key + s for s in "abcdefghijklmnopqrstuvwxyz" if key + s not in taken)
            new = _with_key(new, key)
        text = text.rstrip("\n") + ("\n\n" if text.strip() else "") + new.strip() + "\n"
        entries = parse_bib(text)
        print(f"ADDED    {ident}: cite {key}" + (f" (key {n.key} is taken by another work)" if key != n.key else ""))
    with open(a.bib, "w", encoding="utf-8") as f:
        f.write(text)
    return 1 if failed else 0


def _key_id(s):
    if "=" not in s:
        raise argparse.ArgumentTypeError(f"{s!r}: give the entry key and the record id the WARN names, as KEY=ID")
    return s


def main(argv=None, today=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("bib")
    c.add_argument("--tex", action="append")
    c.add_argument("--online", action="store_true")
    c.add_argument("--discover", action="store_true")
    c.add_argument("--provider")
    c.add_argument("--accept", action="append", type=_key_id, metavar="KEY=ID")
    c.add_argument("--retry-after", type=int, default=180)
    c.add_argument("--patch")
    c.add_argument("--ledger")
    ad = sub.add_parser("add")
    ad.add_argument("bib")
    ad.add_argument("ids", nargs="+")
    ad.add_argument("--provider")
    a = p.parse_args(argv)
    return cmd_check(a, today) if a.cmd == "check" else cmd_add(a)


if __name__ == "__main__":
    sys.exit(main())
