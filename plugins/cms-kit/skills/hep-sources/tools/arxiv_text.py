"""Fetch the full text of an arXiv paper into a research cache, as plain text for reading and quote checks.

Usage:
  python3 arxiv_text.py <cache_root> <arXiv id> [<arXiv id> ...] [--source]
Writes <cache_root>/<id>/text.txt (the PDF via pdftotext; paper.pdf kept), the complete text for reading and quote
checks, its origin in text.source, and html.txt from the arXiv HTML (math as $<LaTeX>$) when there is one, which is reported as incomplete when
much shorter than the PDF text. --source also unpacks the LaTeX source (https://arxiv.org/e-print/<id>) into <cache_root>/<id>/src/, the most
exact text for equations and tables. Existing files are kept; an HTML-only text.txt is redone from the PDF once
pdftotext is available. <id> drops its version suffix, and "/" in old-style ids becomes "_". Each line starts with
ok, html-only or no-text; the exit status is 1 unless all are ok. System Python 3, standard library (+ pdftotext).
"""
import argparse
import gzip
import html.parser
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request

PAUSE = 3.0  # arXiv asks automated clients for at most one request every 3 s
_last = [0.0]
SKIP = {"script", "style", "nav", "header", "footer", "button"}
BLOCK = {"p", "div", "section", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "table", "figcaption", "br",
         "blockquote", "dd", "dt"}


class _Text(html.parser.HTMLParser):
    """Visible text of an arXiv (LaTeXML) page; <math> becomes $alttext$."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.math = [], 0, 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        elif tag == "math":
            if not self.skip and not self.math:
                alt = dict(attrs).get("alttext")
                if alt:
                    self.out.append(f" ${alt}$ ")
            self.math += 1
        elif tag in BLOCK:
            self.out.append("\n")
        elif tag == "td":
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag == "math":
            self.math = max(0, self.math - 1)
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip and not self.math:
            self.out.append(re.sub(r"\s+", " ", data))


def html_to_text(page):
    p = _Text()
    p.feed(page)
    text = "".join(p.out)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip() + "\n"


def _get(url):
    wait = PAUSE - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": "hep-sources-arxiv-text/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, b"", ""
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e).encode(), ""
    finally:
        _last[0] = time.monotonic()


def safe_extract(tar, dest):
    """Extract regular files and directories only, all inside dest; returns the names skipped."""
    root = os.path.realpath(dest)
    skipped = []
    for m in tar.getmembers():
        target = os.path.realpath(os.path.join(root, m.name))
        if not (m.isfile() or m.isdir()) or os.path.commonpath([root, target]) != root:
            skipped.append(m.name)
            continue
        if m.isdir():
            os.makedirs(target, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with tar.extractfile(m) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
    return skipped


def unpack_source(body, dest):
    """arXiv e-print: a tar (usually gzipped) or a single gzipped .tex file."""
    os.makedirs(dest, exist_ok=True)
    try:
        with tarfile.open(fileobj=io.BytesIO(body)) as tar:
            return "tar", safe_extract(tar, dest)
    except tarfile.ReadError:
        pass
    data = body
    if body[:2] == b"\x1f\x8b":
        data = gzip.decompress(body)
    with open(os.path.join(dest, "main.tex"), "wb") as f:
        f.write(data)
    return "single", []


def coverage(html_text, pdf_text):
    """Words of the HTML rendering per word of the PDF text; arXiv HTML is sometimes cut off where conversion failed."""
    n = len(pdf_text.split())
    return len(html_text.split()) / n if n else 0.0


def cache_dir_name(aid):
    return re.sub(r"v\d+$", "", aid).replace("/", "_")


def fetch(root, aid, source=False):
    """Status strings; the first is "ok", "html-only" or "no-text"."""
    d = os.path.join(root, cache_dir_name(aid))
    os.makedirs(d, exist_ok=True)
    text_path, html_path, pdf, origin = (os.path.join(d, n) for n in ("text.txt", "html.txt", "paper.pdf", "text.source"))
    status = []
    prior = "pdf" if os.path.exists(text_path) else ""
    if os.path.exists(origin):
        with open(origin) as f:
            prior = f.read().strip()
    if not os.path.exists(html_path):
        code, body, ctype = _get(f"https://arxiv.org/html/{aid}")
        if code == 200 and "html" in ctype and b"ltx_" in body:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html_to_text(body.decode("utf-8", errors="replace")))
    if prior != "pdf" and shutil.which("pdftotext"):
        if not os.path.exists(pdf):
            code, body, _ = _get(f"https://arxiv.org/pdf/{aid}")
            if code == 200 and body.startswith(b"%PDF"):
                with open(pdf, "wb") as f:
                    f.write(body)
            else:
                status.append(f"PDF HTTP {code}")
        if os.path.exists(pdf):
            try:
                subprocess.run(["pdftotext", "-enc", "UTF-8", pdf, text_path], check=True)
                with open(origin, "w") as f:
                    f.write("pdf\n")
                prior = "new-pdf"
            except subprocess.CalledProcessError:
                # A corrupt download is removed so the next run fetches it again.
                os.remove(pdf)
                if os.path.exists(text_path) and prior != "html-only":
                    os.remove(text_path)
                status.append("pdftotext failed (paper.pdf removed)")
    if prior in ("pdf", "new-pdf"):
        result = "ok"
        status.append("text.txt kept" if prior == "pdf" else "text.txt from PDF")
        if os.path.exists(html_path):
            with open(html_path, encoding="utf-8") as h, open(text_path, encoding="utf-8", errors="replace") as t:
                c = coverage(h.read(), t.read())
            status.append(f"html.txt {c:.0%} of the PDF's words" + (" (INCOMPLETE: use text.txt)" if c < 0.7 else ""))
    elif os.path.exists(html_path):
        result = "html-only"
        shutil.copyfile(html_path, text_path)
        with open(origin, "w") as f:
            f.write("html-only\n")
        status.append("text.txt from HTML only (no PDF text: completeness unchecked)")
    else:
        result = "no-text"
    status.insert(0, result)
    if source:
        src = os.path.join(d, "src")
        if os.path.isdir(src):
            status.append("source kept")
        else:
            code, body, _ = _get(f"https://arxiv.org/e-print/{aid}")
            if code != 200 or not body:
                status.append(f"source HTTP {code}")
            else:
                kind, skipped = unpack_source(body, src)
                status.append(f"source {kind}" + (f", skipped {skipped}" if skipped else ""))
    return status


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cache")
    p.add_argument("ids", nargs="+")
    p.add_argument("--source", action="store_true")
    a = p.parse_args(argv)
    failed = 0
    for aid in a.ids:
        status = fetch(a.cache, aid, a.source)
        failed += status[0] != "ok"
        print(aid, "; ".join(status), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
