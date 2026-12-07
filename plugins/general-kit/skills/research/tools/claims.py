"""Search, extend and check a claims index (research skill): "cite <sources> to support <claim>".

Index layout: one markdown file per topic (`<topic>.md`, a `# Title` line, then entries) and `refs.bib` at the root
holding every cited source. An entry:

    ## <claim-id>
    - claim: <exact wording, with its conditions>
    - sources:
      - <bib key>, <location>: "<verbatim quote>"
    - verified: <YYYY-MM-DD>, <how it was checked>
    - status: verified
    - used-in: <project>:<path>, ...        (optional)
    - notes: <text>                         (optional)

Usage:
  python3 claims.py search <index> <term> [<term> ...]      # entries containing every term (case-insensitive)
  python3 claims.py add <index> --topic <file stem> [--title T] --id <id> --claim <text>
        --source '<key>|<location>|<quote>' [--source ...] --verified '<date>, <how>' [--bib <file.bib>]
        [--used-in <text>]
  python3 claims.py check <index> [--texts <dir>]
`add` copies from --bib only the entries its sources cite that refs.bib lacks. `check --texts` looks for each quote in
`<dir>/<key>.txt` or `<dir>/<eprint>/text.txt`, with `/` in old-style ids written as `_` (quotecheck.py rules). System Python 3, standard library only.
"""
import argparse
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quotecheck  # noqa: E402

STATUSES = ("verified", "needs-recheck")
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SOURCE_RE = re.compile(r'^\s+- ([^,\s]+), (.+?): "(.*)"\s*$')
FIELD_RE = re.compile(r"^- ([a-z-]+):\s*(.*)$")
BIBKEY_RE = re.compile(r"@\s*\w+\s*\{\s*([^,\s]+)\s*,")


def parse_topic(text, path=""):
    """Entries of one topic file: dicts with id, line, fields, sources, problems."""
    entries, cur, in_sources = [], None, False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            cur = {"id": line[3:].strip(), "file": path, "line": n, "fields": {}, "sources": [], "problems": []}
            entries.append(cur)
            in_sources = False
            continue
        if cur is None or not line.strip():
            continue
        m = FIELD_RE.match(line)
        if m:
            name, value = m.groups()
            if name in cur["fields"]:
                cur["problems"].append(f"field {name} repeated")
            cur["fields"][name] = value
            in_sources = name == "sources"
            continue
        if in_sources:
            s = SOURCE_RE.match(line)
            if s:
                cur["sources"].append({"key": s.group(1), "location": s.group(2), "quote": s.group(3)})
            else:
                cur["problems"].append(f"unparsed source line: {line.strip()}")
            continue
        cur["problems"].append(f"unparsed line {n}: {line.strip()}")
    return entries


def topic_files(index):
    return sorted(os.path.join(index, f) for f in os.listdir(index) if f.endswith(".md") and f != "README.md")


def load(index):
    entries = []
    for path in topic_files(index):
        with open(path, encoding="utf-8") as f:
            entries += parse_topic(f.read(), os.path.basename(path))
    return entries


def bib_entries(text):
    """{key: entry text} of a BibTeX file; duplicate keys are kept under key + '#2', '#3', ..."""
    out, starts = {}, [m for m in BIBKEY_RE.finditer(text)]
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        key, k = m.group(1), m.group(1)
        n = 2
        while k in out:
            k, n = f"{key}#{n}", n + 1
        out[k] = text[m.start():end].strip()
    return out


def eprint_of(entry):
    m = re.search(r'\beprint\s*=\s*[{"]\s*([^}"\s]+)', entry)
    return m.group(1) if m else ""


def cache_dir_name(arxiv_id):
    """Cache directory of an arXiv id, as arxiv_text.py names it."""
    return re.sub(r"v\d+$", "", arxiv_id).replace("/", "_")


def problems(entries, bib):
    """[(file, line, message)] for the whole index."""
    out, seen = [], {}
    for e in entries:
        where = (e["file"], e["line"])
        msg = list(e["problems"])
        if not ID_RE.match(e["id"]):
            msg.append(f"id {e['id']!r} is not lower-case-with-hyphens")
        if e["id"] in seen:
            msg.append(f"id {e['id']} also at {seen[e['id']][0]}:{seen[e['id']][1]}")
        seen.setdefault(e["id"], where)
        for f in ("claim", "verified", "status"):
            if not e["fields"].get(f, "").strip():
                msg.append(f"missing {f}")
        if "sources" not in e["fields"] or not e["sources"]:
            msg.append("no sources")
        status = e["fields"].get("status", "").strip()
        if status and status not in STATUSES:
            msg.append(f"status {status!r} not in {STATUSES}")
        date = e["fields"].get("verified", "")[:10]
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            if e["fields"].get("verified"):
                msg.append("verified does not start with a YYYY-MM-DD date")
        for s in e["sources"]:
            if s["key"] not in bib:
                msg.append(f"source key {s['key']} not in refs.bib")
            if not s["quote"].strip():
                msg.append(f"source {s['key']} has an empty quote")
        out += [(e["file"], e["line"], m) for m in msg]
    for k in bib:
        if "#" in k:
            out.append(("refs.bib", 0, f"duplicate BibTeX key {k.split('#')[0]}"))
    return out


def quote_results(entries, bib, texts):
    """[(entry id, key, verdict)] with verdict found / MISSING / unchecked / no-text."""
    out, cache = [], {}
    for e in entries:
        for s in e["sources"]:
            cands = [os.path.join(texts, s["key"] + ".txt")]
            ep = eprint_of(bib.get(s["key"], ""))
            if ep:
                cands.append(os.path.join(texts, cache_dir_name(ep), "text.txt"))
            path = next((c for c in cands if os.path.isfile(c)), None)
            if path is None:
                out.append((e["id"], s["key"], "no-text"))
                continue
            if path not in cache:
                with open(path, encoding="utf-8", errors="replace") as f:
                    cache[path] = quotecheck.prepare(f.read())
            out.append((e["id"], s["key"], quotecheck.verdict(s["quote"], cache[path])))
    return out


def matches(entry, terms):
    hay = " ".join([entry["id"], *entry["fields"].values(),
                    *(" ".join(s.values()) for s in entry["sources"])]).lower()
    return all(t.lower() in hay for t in terms)


def render(entry_id, claim, sources, verified, status="verified", used_in="", notes=""):
    lines = [f"## {entry_id}", f"- claim: {claim}", "- sources:"]
    lines += [f'  - {k}, {loc}: "{q}"' for k, loc, q in sources]
    lines += [f"- verified: {verified}", f"- status: {status}"]
    if used_in:
        lines.append(f"- used-in: {used_in}")
    if notes:
        lines.append(f"- notes: {notes}")
    return "\n".join(lines) + "\n"


def read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


def cmd_add(a):
    bib_path = os.path.join(a.index, "refs.bib")
    bib = bib_entries(read(bib_path))
    new_bib = bib_entries(read(a.bib)) if a.bib else {}
    sources = []
    for s in a.source:
        parts = s.split("|", 2)
        if len(parts) != 3 or not all(p.strip() for p in parts):
            sys.exit(f"--source must be 'key|location|quote', got {s!r}")
        sources.append(tuple(p.strip() for p in parts))
    if not ID_RE.match(a.topic):
        sys.exit(f"--topic {a.topic!r} must be a lower-case-with-hyphens file stem")
    if any(e["id"] == a.id for e in load(a.index)):
        sys.exit(f"id {a.id} already exists; edit that entry instead")
    missing = [k for k, _, _ in sources if k not in bib and k not in new_bib]
    if missing:
        sys.exit(f"no BibTeX for {missing}: pass --bib with the verbatim entries")
    added = list(dict.fromkeys(k for k, _, _ in sources if k not in bib))
    text = render(a.id, a.claim, sources, a.verified, used_in=a.used_in or "")
    errs = problems(parse_topic(text, "new"), {**bib, **new_bib})
    if errs:
        sys.exit("\n".join(m for _, _, m in errs))
    topic = os.path.join(a.index, a.topic + ".md")
    old = read(topic)
    if not old:
        old = f"# {a.title or a.topic}\n"
    with open(topic, "w", encoding="utf-8") as f:
        f.write(old.rstrip("\n") + "\n\n" + text)
    if added:
        old_bib = read(bib_path)
        with open(bib_path, "w", encoding="utf-8") as f:
            f.write(old_bib.rstrip("\n") + ("\n\n" if old_bib.strip() else "")
                    + "\n\n".join(new_bib[k] for k in added) + "\n")
    print(f"added {a.id} to {topic}; BibTeX added: {', '.join(added) or 'none'}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("index")
    s.add_argument("terms", nargs="+")
    ad = sub.add_parser("add")
    ad.add_argument("index")
    ad.add_argument("--topic", required=True)
    ad.add_argument("--title")
    ad.add_argument("--id", required=True)
    ad.add_argument("--claim", required=True)
    ad.add_argument("--source", action="append", required=True)
    ad.add_argument("--verified", required=True)
    ad.add_argument("--bib")
    ad.add_argument("--used-in")
    c = sub.add_parser("check")
    c.add_argument("index")
    c.add_argument("--texts")
    a = p.parse_args(argv)

    if a.cmd == "add":
        return cmd_add(a)
    entries = load(a.index)
    if a.cmd == "search":
        hits = [e for e in entries if matches(e, a.terms)]
        for e in hits:
            print(f"{e['file']}:{e['line']} {e['id']}\n  claim: {e['fields'].get('claim', '')}")
            for s in e["sources"]:
                print(f"  - {s['key']}, {s['location']}: \"{s['quote']}\"")
            print(f"  status: {e['fields'].get('status', '')}; verified: {e['fields'].get('verified', '')}")
        print(f"hits={len(hits)} of {len(entries)}")
        return 0
    bib = bib_entries(read(os.path.join(a.index, "refs.bib")))
    errs = problems(entries, bib)
    for f, n, m in errs:
        print(f"{f}:{n}: {m}")
    bad = len(errs)
    if a.texts:
        res = quote_results(entries, bib, a.texts)
        for i, k, v in res:
            if v != "found":
                print(f"quote {v}: {i} ({k})")
        bad += sum(v == "MISSING" for _, _, v in res)
        print("quotes: " + ", ".join(f"{v}={sum(r[2] == v for r in res)}"
                                     for v in ("found", "MISSING", "unchecked", "no-text")))
    print(f"entries={len(entries)} problems={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
