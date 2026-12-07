"""Fetch a paper's full text into a research cache: text to read and quote, the PDF and LaTeX source for figures and
tables, and an index of the figures and tables (hep-sources skill).

Usage:
  python3 fulltext.py fetch  <cache> <id> [<id> ...] [--no-source]
  python3 fulltext.py figure <cache> <source id> <figure number> [--dpi N]
  python3 fulltext.py page   <cache> <source id> <page> [<page> ...] [--dpi N]
An id is an arXiv id, DOI, INSPIRE texkey or record id. The source id (the cache directory) is the arXiv id without
its version, with "/" written as "_", else ins<INSPIRE record id>.

fetch writes <cache>/<source id>/:
  paper.pdf, text.txt  the PDF and its text (pdftotext, pages separated by form feeds): read and quote this text
  text.source          pdf or html-only (a second line marks a scan); paper.url: where a non-arXiv PDF came from
  html.txt             the arXiv HTML (math as $LaTeX$), reported INCOMPLETE when much shorter than the PDF text
  src/                 the arXiv LaTeX source (unless --no-source): exact tables and equations, the figure files
  floats.md            every figure and table: number, PDF page, caption, source file and line, figure files
  ids.txt              the paper's arXiv id, DOIs, texkeys and INSPIRE record id
A paper without arXiv gets a PDF hosted by INSPIRE (often a scan) or the publisher PDF named on the DOI's landing page
(citation_pdf_url; works where the network has a subscription). When none can be fetched (some publishers refuse
automated access), save the PDF by hand as <cache>/<source id>/paper.pdf and run fetch again.
A scanned PDF (page images, an OCR text layer) is reported as a scan, and text.source says so. fetch keeps paper.pdf,
text.txt, html.txt and src/ when they exist, and rewrites ids.txt and floats.md.
figure and page write images into <cache>/<source id>/figures/ for viewing (overwriting earlier ones): a figure's PDF
page and its source panels (PDF and EPS panels rendered to PNG, PNG and JPG panels copied), or whole pages. Each fetch
line starts with ok, html-only, image-only or no-text; the exit status is 1 unless all are ok. System Python 3,
standard library, poppler-utils (pdftotext, pdftoppm, pdfimages, pdffonts), gs for EPS.
"""
import argparse
import difflib
import gzip
import html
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
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inspire  # noqa: E402

PAUSE = 3.0  # arXiv asks automated clients for at most one request every 3 s; used for every host
_last = {}
LOOKUP_FIELDS = "control_number,arxiv_eprints.value,dois.value,texkeys,documents"
MIN_WORDS_PER_PAGE = 50
MATCH = 0.5
SCAN_PIXELS = 1_000_000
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
    """(HTTP status, or 0 on a network error; body; content type; final URL after redirects)."""
    host = urllib.parse.urlsplit(url).netloc
    wait = PAUSE - (time.monotonic() - _last.get(host, -PAUSE))
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": "hep-sources-fulltext/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read(), r.headers.get("Content-Type", ""), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, b"", "", url
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e).encode(), "", url
    finally:
        _last[host] = time.monotonic()


class Unresolved(LookupError):
    """An id INSPIRE cannot resolve to exactly one record, or INSPIRE unreachable."""


def lookup(ident):
    """INSPIRE metadata of the single record for ident; raises Unresolved otherwise."""
    q = inspire.id_query(ident)
    try:
        hits = inspire._get({"q": q, "size": 2, "fields": LOOKUP_FIELDS})["hits"]["hits"]
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        raise Unresolved(f"INSPIRE unreachable for {q}: {e}") from e
    if len(hits) != 1:
        raise Unresolved(f"{len(hits) if len(hits) < 2 else 'several'} INSPIRE records for {q}")
    return hits[0]["metadata"]


def ids_lines(meta):
    out = [f"arxiv: {e['value']}" for e in meta.get("arxiv_eprints", [])]
    out += [f"doi: {d['value']}" for d in meta.get("dois", [])]
    out += [f"texkey: {t}" for t in meta.get("texkeys", [])]
    out.append(f"recid: {meta['control_number']}")
    return list(dict.fromkeys(out))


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
    """Words of the HTML rendering per word of the PDF text; arXiv HTML stops where its conversion failed."""
    n = len(pdf_text.split())
    return len(html_text.split()) / n if n else 0.0


def cache_dir_name(aid):
    return re.sub(r"v\d+$", "", aid).replace("/", "_")


def _meta_tags(page):
    """{name: content} of a page's <meta> tags (attributes in any order, entities decoded)."""
    out = {}
    for tag in re.findall(r"<meta\b[^>]*>", page, re.I):
        attrs = {k.lower(): html.unescape(v) for k, v in re.findall(r'([\w:-]+)\s*=\s*["\']([^"\']*)["\']', tag)}
        if "name" in attrs and "content" in attrs:
            out.setdefault(attrs["name"].lower(), attrs["content"])
    return out


def pdf_links(page, doi):
    """hrefs of a page that name a PDF of this DOI (publishers whose citation_pdf_url leads back to the page)."""
    hrefs = [html.unescape(h) for h in re.findall(r'href\s*=\s*["\']([^"\']+)["\']', page, re.I)]
    return [h for h in hrefs if "pdf" in h.lower() and doi.lower() in urllib.parse.unquote(h).lower()]


def landing_pdf_urls(doi):
    """(candidate PDF URLs from the DOI landing page: its citation_pdf_url, then its links to a PDF of the DOI; note)."""
    code, body, _, final = _get("https://doi.org/" + doi)
    if code != 200:
        return [], f"doi.org/{doi}: HTTP {code}"
    page = body.decode("utf-8", errors="replace")
    named = _meta_tags(page).get("citation_pdf_url")
    urls = [urllib.parse.urljoin(final, u) for u in ([named] if named else []) + pdf_links(page, doi)]
    return list(dict.fromkeys(urls))[:3], ("" if urls else f"{final}: no PDF link")


def fetch_pdf_without_arxiv(meta, d, status):
    """INSPIRE-hosted files first, then each DOI's publisher PDF; writes paper.pdf and paper.url."""
    urls = [doc["url"] for doc in meta.get("documents", []) if doc.get("url") and not doc.get("hidden")]
    dois = list(dict.fromkeys(x["value"] for x in meta.get("dois", [])))
    tried = []
    for doi in [None] + dois:
        if doi:
            urls, note = landing_pdf_urls(doi)
            if note:
                tried.append(note)
        for url in urls:
            code, body, _, _ = _get(url)
            if code == 200 and body.startswith(b"%PDF"):
                with open(os.path.join(d, "paper.pdf"), "wb") as f:
                    f.write(body)
                with open(os.path.join(d, "paper.url"), "w") as f:
                    f.write(url + "\n")
                return True
            tried.append(f"{url}: HTTP {code}" + (" (not a PDF)" if code == 200 else ""))
    status += tried
    where = f"https://doi.org/{dois[0]}" if dois else "the publisher"
    status.append(f"manual: save the PDF from {where} as {os.path.join(d, 'paper.pdf')} and run fetch again")
    return False


def is_scan(pdf, n_pages):
    """A scanned PDF: images covering at least SCAN_PIXELS on 80% of its pages, and at most 3 fonts (an OCR layer)."""
    if not (shutil.which("pdfimages") and shutil.which("pdffonts")) or n_pages < 1:
        return False
    try:
        images = subprocess.check_output(["pdfimages", "-list", pdf], text=True, stderr=subprocess.DEVNULL)
        fonts = subprocess.check_output(["pdffonts", pdf], text=True, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, OSError):
        return False
    area = {}
    for line in images.splitlines()[2:]:
        f = line.split()
        if len(f) > 4 and f[2] == "image" and f[3].isdigit() and f[4].isdigit():
            area[f[0]] = area.get(f[0], 0) + int(f[3]) * int(f[4])
    scanned = sum(a >= SCAN_PIXELS for a in area.values())
    return scanned >= 0.8 * n_pages and len(fonts.splitlines()[2:]) <= 3


def _origin(path):
    """First line of text.source ('' when missing) and whether it records a scan."""
    if not os.path.exists(path):
        return "", False
    lines = _read(path).splitlines()
    return (lines[0].strip() if lines else ""), any(l.startswith("scan") for l in lines[1:])


def fetch(root, ident, source=True):
    """(status strings, the first ok / html-only / image-only / no-text; source id, None when unresolved)."""
    q = inspire.id_query(ident)
    aid = re.sub(r"^(arXiv:|arxiv:)", "", ident.strip()) if q.startswith("arxiv:") else ""
    status = []
    try:
        meta = lookup(ident)
    except Unresolved as e:
        if not aid:
            return ["no-text", str(e)], None
        meta = None
        status.append(f"no ids.txt ({e})")
    if not aid:
        aid = (meta.get("arxiv_eprints") or [{}])[0].get("value", "")
    sid = cache_dir_name(aid) if aid else f"ins{meta['control_number']}"
    d = os.path.join(root, sid)
    os.makedirs(d, exist_ok=True)
    if meta:
        with open(os.path.join(d, "ids.txt"), "w") as f:
            f.write("\n".join(ids_lines(meta)) + "\n")
    text_path, html_path, pdf, origin = (os.path.join(d, n) for n in ("text.txt", "html.txt", "paper.pdf", "text.source"))
    prior, scan = _origin(origin)
    if not prior and os.path.exists(text_path):
        prior = "pdf"
    if aid and not os.path.exists(html_path):
        code, body, ctype, _ = _get(f"https://arxiv.org/html/{aid}")
        if code == 200 and "html" in ctype and b"ltx_" in body:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html_to_text(body.decode("utf-8", errors="replace")))
    if prior != "pdf" and shutil.which("pdftotext"):
        if not os.path.exists(pdf):
            if aid:
                code, body, _, _ = _get(f"https://arxiv.org/pdf/{aid}")
                if code == 200 and body.startswith(b"%PDF"):
                    with open(pdf, "wb") as f:
                        f.write(body)
                else:
                    status.append(f"PDF HTTP {code}")
            else:
                fetch_pdf_without_arxiv(meta, d, status)
        if os.path.exists(pdf):
            try:
                subprocess.run(["pdftotext", "-enc", "UTF-8", pdf, text_path], check=True)
                text = _read(text_path)
                scan = is_scan(pdf, text.count("\f"))
                with open(origin, "w") as f:
                    f.write("pdf\n" + ("scan (OCR text)\n" if scan else ""))
                prior = "new-pdf"
            except subprocess.CalledProcessError:
                # A corrupt download is removed so the next run fetches it again.
                os.remove(pdf)
                if os.path.exists(text_path) and prior != "html-only":
                    os.remove(text_path)
                status.append("pdftotext failed (paper.pdf removed)")
    if prior in ("pdf", "new-pdf"):
        text = _read(text_path)
        per_page = len(text.split()) / max(1, text.count("\f"))
        result = "ok" if per_page >= MIN_WORDS_PER_PAGE else "image-only"
        status.append("text.txt kept" if prior == "pdf" else "text.txt from PDF")
        if result == "image-only":
            status.append(f"{per_page:.0f} words per page: a scan without a text layer; read the pages as images (page)")
        elif scan:
            status.append("scan: text.txt is OCR (quote words only; check against the page images)")
        if os.path.exists(os.path.join(d, "paper.url")):
            status.append(f"read {_read(os.path.join(d, 'paper.url')).strip()} (cite the version read)")
        if os.path.exists(html_path):
            c = coverage(_read(html_path), text)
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
    if source and aid:
        status.append(fetch_source(aid, os.path.join(d, "src")))
    if os.path.exists(text_path):
        fl = floats(_read(text_path), os.path.join(d, "src"), paged=result != "html-only")
        with open(os.path.join(d, "floats.md"), "w", encoding="utf-8") as f:
            f.write(render_floats(sid, fl))
        status.append(f"floats.md: {sum(e['kind'] == 'Figure' for e in fl)} figures, "
                      f"{sum(e['kind'] == 'Table' for e in fl)} tables")
    return status, sid


def fetch_source(aid, src):
    if os.path.isdir(src):
        return "source kept"
    code, body, _, _ = _get(f"https://arxiv.org/e-print/{aid}")
    if code != 200 or not body:
        return f"source HTTP {code}"
    if body.startswith(b"%PDF"):
        return "source: none (PDF-only submission)"
    kind, skipped = unpack_source(body, src)
    return f"source {kind}" + (f", skipped {skipped}" if skipped else "")


# ---- figures and tables ----

CAPTION_RE = re.compile(r"^(Figure|Fig\.|FIG\.|Table|TABLE)\s*([A-Z]?\.?\d+[a-z]?|[IVXLC]+)\s*[.:]\s*(.*)")
INPUT_RE = re.compile(r"\\(?:input|include)\s*\{([^}]+)\}|\\input\s+([A-Za-z0-9_./-]+)")
BEGIN_RE = re.compile(r"\\begin\{(figure\*?|table\*?|sidewaysfigure\*?|sidewaystable\*?)\}")
GRAPHICS_RE = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")
GRAPHICSPATH_RE = re.compile(r"\\graphicspath\s*\{((?:\s*\{[^}]*\})+)\s*\}")
CAPTION_CMD_RE = re.compile(r"\\(?:top)?caption\s*(\[[^\]]*\])?\s*\{")  # \topcaption: CMS tables
SUB_ENV_RE = re.compile(r"\\begin\{(subfigure|subtable)\}.*?\\end\{\1\}", re.S)
EXTS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps", ".ps")
MATCH_LINES = 40


def pdf_captions(text):
    """[(kind, number, page, caption, match text)] for each line that opens a caption; pages counted from 1. The
    caption shown runs to the next blank line; the text used for matching runs on to the next caption (at most
    MATCH_LINES lines), because pdftotext puts a figure's own labels between caption lines."""
    out = []
    for p, page in enumerate(text.split("\f"), 1):
        lines = page.splitlines()
        for i, line in enumerate(lines):
            m = CAPTION_RE.match(line.strip())
            if not m:
                continue
            kind = "Figure" if m.group(1).lower().startswith("fig") else "Table"
            span = [m.group(3)]
            for nxt in lines[i + 1:i + MATCH_LINES]:
                if CAPTION_RE.match(nxt.strip()):
                    break
                span.append(nxt)
            shown = span[:next((k for k, l in enumerate(span) if not l.strip()), len(span))]
            out.append((kind, m.group(2), p, " ".join(" ".join(shown).split())[:600], " ".join(" ".join(span).split())))
    return out


def strip_comments(tex):
    return re.sub(r"(?<!\\)%.*", "", tex)


def _inside(root, path):
    return os.path.commonpath([os.path.realpath(root), os.path.realpath(path)]) == os.path.realpath(root)


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def main_tex(src):
    """The main file: a .tex with \\documentclass and \\begin{document}; not a standalone figure; the largest."""
    found = []
    for dirpath, _, files in os.walk(src):
        for name in files:
            if name.endswith(".tex"):
                path = os.path.join(dirpath, name)
                t = strip_comments(_read(path))
                if "\\documentclass" in t and "\\begin{document}" in t:
                    found.append(("{standalone}" in t, -len(t), path))
    return sorted(found)[0][2] if found else None


def braced(text, i):
    """Content of the brace group opening at text[i] == '{' (None if unbalanced)."""
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{" and text[j - 1:j] != "\\":
            depth += 1
        elif text[j] == "}" and text[j - 1:j] != "\\":
            depth -= 1
            if depth == 0:
                return text[i + 1:j]
    return None


def captions(body):
    """[(caption, graphics)] of one float body: one item per \\caption outside subfigure and subtable environments;
    each gets the graphics since the previous caption, and the last also those after it."""
    masked = SUB_ENV_RE.sub(lambda m: re.sub(r"\\(top)?caption", r"\\subcap", m.group(0)), body)
    out, start = [], 0
    for m in CAPTION_CMD_RE.finditer(masked):
        cap = braced(masked, m.end() - 1)
        if cap is None:
            continue
        end = m.end() - 1 + len(cap) + 2
        out.append([" ".join(cap.split()), GRAPHICS_RE.findall(masked[start:end])])
        start = end
    if out:
        out[-1][1] += GRAPHICS_RE.findall(masked[start:])
    return [tuple(c) for c in out] or [("", GRAPHICS_RE.findall(masked))]


def tex_floats(src):
    """[{kind, env, file, line, caption, graphics, files, includes}] of the source's figures and tables in document
    order, one per caption."""
    main = main_tex(src) if os.path.isdir(src) else None
    if not main:
        return []
    out, seen, gpaths = [], set(), [""]

    def resolve(m, here):
        name = (m.group(1) or m.group(2)).strip()
        for base in (os.path.dirname(main), here):
            for ext in ("", ".tex"):
                path = os.path.join(base, name + ext)
                if os.path.isfile(path) and _inside(src, path):
                    return path
        return None

    def expand(text, here, included, done):
        """text with \\input files inside a float body inlined (their paths added to included); each file at most
        once per float (done: real paths already read), which bounds the work on any source."""
        def sub(m):
            path = resolve(m, here)
            if not path or os.path.realpath(path) in done:
                return ""
            done.add(os.path.realpath(path))
            included.append(os.path.relpath(path, os.path.dirname(src)))
            return expand(strip_comments(_read(path)), os.path.dirname(path), included, done)
        return INPUT_RE.sub(sub, text)

    def walk(path):
        if path in seen:
            return
        seen.add(path)
        text = strip_comments(_read(path))
        for g in GRAPHICSPATH_RE.findall(text):
            gpaths.extend(re.findall(r"\{([^}]*)\}", g))
        pos = 0
        while True:
            mi, mb = INPUT_RE.search(text, pos), BEGIN_RE.search(text, pos)
            if mi and (not mb or mi.start() < mb.start()):
                sub = resolve(mi, os.path.dirname(path))
                if sub:
                    walk(sub)
                pos = mi.end()
                continue
            if not mb:
                return
            env = mb.group(1)
            end = text.find(f"\\end{{{env}}}", mb.end())
            end = len(text) if end < 0 else end
            included = []
            body = expand(text[mb.end():end], os.path.dirname(path), included, {os.path.realpath(path)})
            for cap, graphics in captions(body):
                out.append({"kind": "Figure" if "figure" in env else "Table", "env": env,
                            "file": os.path.relpath(path, os.path.dirname(src)),
                            "line": text.count("\n", 0, mb.start()) + 1, "caption": cap, "graphics": graphics,
                            "includes": included})
            pos = end

    walk(main)
    for f in out:
        f["files"] = [graphic_file(src, os.path.dirname(main), gpaths, g) for g in f["graphics"]]
    return out


def graphic_file(src, base, gpaths, name):
    """Path (relative to the cache directory) of an \\includegraphics argument, or the name + ' (missing)'."""
    for gp in gpaths:
        for ext in EXTS:
            path = os.path.join(base, gp, name.strip() + ext)
            if os.path.isfile(path) and _inside(src, path):
                return os.path.relpath(path, os.path.dirname(src))
    return name.strip() + " (missing)"


def caption_tokens(s):
    """Lower-case words and numbers of a caption without LaTeX markup ($A_{0}$ and A0 both give a0; label, ref and
    cite arguments dropped)."""
    s = re.sub(r"\\(?:label|ref|eqref|cite\w*)\s*\{[^}]*\}", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?", " ", s)
    s = re.sub(r"[{}_^$\\]", "", s)
    return re.findall(r"[a-z0-9]+", s.lower())


def similarity(pdf_caption, tex_caption):
    """0 to 1: the source caption's tokens found in order near the start of the PDF caption, 2m / (n + spread), with m
    tokens matched of n and spread the PDF tokens from the caption's start to the last match; pdftotext may put a
    figure's own labels inside the caption and run it on into body text, which may repeat another caption."""
    t = caption_tokens(tex_caption)
    if not t:
        return 0.0
    p = caption_tokens(pdf_caption)[:3 * len(t) + 20]
    blocks = [b for b in difflib.SequenceMatcher(None, p, t, autojunk=False).get_matching_blocks() if b.size]
    if not blocks:
        return 0.0
    spread = blocks[-1].a + blocks[-1].size
    return 2 * sum(b.size for b in blocks) / (len(t) + spread)


def _number_key(number):
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.findall(r"\d+|\D+", number)]


def floats(text, src, paged=True):
    """Figures and tables: numbers and pages from the PDF captions; each caption matched to at most one source
    caption and each source caption to at most one PDF caption, best similarity first. Without page breaks
    (paged False: text not from a PDF) no pages are given."""
    tex = tex_floats(src)
    caps = pdf_captions(text)
    pairs = sorted(((similarity(c[4], t["caption"]), ci, ti)
                    for ci, c in enumerate(caps) for ti, t in enumerate(tex) if t["kind"] == c[0]), reverse=True)
    match, used = {}, set()
    for score, ci, ti in pairs:
        if score < MATCH:
            break
        if ci not in match and ti not in used:
            match[ci] = (score, ti)
            used.add(ti)
    entries = {}
    for ci, (kind, num, page, cap, _) in enumerate(caps):
        score, ti = match.get(ci, (0.0, None))
        entries.setdefault((kind, num), {"kind": kind, "number": num, "occ": []})["occ"].append((-score, page, cap, ti))
    for e in entries.values():
        e["occ"].sort(key=lambda o: (o[0], o[1]))
        _, _, e["caption"], ti = e["occ"][0]
        e["pages"] = list(dict.fromkeys(o[1] for o in e["occ"])) if paged else []
        e["tex"] = tex[ti] if ti is not None else None
    out = sorted(entries.values(), key=lambda e: (e["kind"] != "Figure", e["pages"][:1], _number_key(e["number"])))
    out += [{"kind": t["kind"], "number": None, "pages": [], "caption": "", "tex": t}
            for i, t in enumerate(tex) if i not in used]
    return out


def render_floats(sid, fl):
    lines = [f"# Figures and tables of {sid}",
             "Pages are pages of paper.pdf counted from 1, best caption match first (fulltext.py page renders them; "
             "fulltext.py figure renders a figure's page and source panels). Numbers come from the PDF captions; a "
             "source caption is matched to them by its words. Includes: files the float's body reads (e.g. table rows).",
             ""]
    for e in fl:
        t = e["tex"]
        if e["number"] is None:
            lines.append(f"## {e['kind']} in the source without a PDF caption match")
        else:
            where = f": PDF page {', '.join(map(str, e['pages']))}" if e["pages"] else " (no PDF: page unknown)"
            lines.append(f"## {e['kind']} {e['number']}{where}")
            lines.append(f"Caption: {e['caption']}")
        if t:
            lines.append(f"Source: {t['file']}:{t['line']} ({t['env']})")
            if t["includes"]:
                lines.append(f"Includes: {', '.join(t['includes'])}")
            if t["files"]:
                lines.append(f"Files: {', '.join(t['files'])}")
            if e["number"] is None:
                lines.append(f"Source caption: {t['caption'][:300]}")
        lines.append("")
    return "\n".join(lines)


def _png(src_file, out, dpi):
    """Render a figure file to out (a .png path); returns the file written (a PNG or JPG panel is copied as is), or a
    note when it cannot."""
    ext = os.path.splitext(src_file)[1].lower()
    if ext == ".pdf":
        subprocess.run(["pdftoppm", "-r", str(dpi), "-singlefile", "-png", src_file, out[:-4]], check=True)
    elif ext in (".png", ".jpg", ".jpeg"):
        out = out[:-4] + ext
        shutil.copyfile(src_file, out)
    elif ext in (".eps", ".ps") and shutil.which("gs"):
        subprocess.run(["gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dEPSCrop", "-sDEVICE=png16m",
                        f"-r{dpi}", f"-sOutputFile={out}", src_file], check=True)
    else:
        return f"cannot render {src_file}"
    return out


def render_page(d, page, dpi, prefix="page"):
    pdf = os.path.join(d, "paper.pdf")
    if not os.path.exists(pdf):
        raise LookupError(f"no {pdf}: fetch the paper first (an HTML-only text has no pages)")
    out = os.path.join(d, "figures", f"{prefix}{page}.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile", "-png", pdf,
                        out[:-4]], check=True)
    except subprocess.CalledProcessError as e:
        raise LookupError(f"pdftoppm could not render page {page} of {pdf} (exit {e.returncode}; "
                          f"pages run from 1 to the PDF's length)") from e
    return out


def figure(root, sid, number, dpi=None):
    """Lines to print: the caption, then the image files of the figure's PDF page and of its source panels."""
    d = os.path.join(root, sid)
    fl = floats(_read(os.path.join(d, "text.txt")), os.path.join(d, "src"))
    e = next((f for f in fl if f["kind"] == "Figure" and f["number"] == number), None)
    if e is None:
        known = [f["number"] for f in fl if f["kind"] == "Figure" and f["number"]]
        raise LookupError(f"no caption of Figure {number} in {sid}/text.txt; captions found: {', '.join(known)}")
    os.makedirs(os.path.join(d, "figures"), exist_ok=True)
    lines = [f"Figure {number}: {e['caption']}",
             f"page {e['pages'][0]}: {render_page(d, e['pages'][0], dpi or 120, prefix=f'fig{number}-page')}"]
    if e["tex"]:
        lines.append(f"source: {e['tex']['file']}:{e['tex']['line']}")
        for k, f in enumerate(e["tex"]["files"], 1):
            if f.endswith(" (missing)"):
                lines.append(f"panel {k}: {f}")
                continue
            out = os.path.join(d, "figures", f"fig{number}-{k}.png")
            try:
                lines.append(f"panel {k}: {_png(os.path.join(d, f), out, dpi or 150)} ({f})")
            except subprocess.CalledProcessError as err:
                lines.append(f"panel {k}: could not render {f} (exit {err.returncode})")
    return lines


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("cache")
    f.add_argument("ids", nargs="+")
    f.add_argument("--no-source", action="store_true")
    g = sub.add_parser("figure")
    g.add_argument("cache")
    g.add_argument("sid")
    g.add_argument("number")
    g.add_argument("--dpi", type=int)
    pg = sub.add_parser("page")
    pg.add_argument("cache")
    pg.add_argument("sid")
    pg.add_argument("pages", nargs="+", type=int)
    pg.add_argument("--dpi", type=int, default=120)
    a = p.parse_args(argv)
    try:
        if a.cmd == "figure":
            print("\n".join(figure(a.cache, a.sid, a.number, a.dpi)))
            return 0
        if a.cmd == "page":
            for n in a.pages:
                print(render_page(os.path.join(a.cache, a.sid), n, a.dpi))
            return 0
    except LookupError as e:
        print(e)
        return 1
    failed = 0
    for ident in a.ids:
        try:
            status, sid = fetch(a.cache, ident, not a.no_source)
        except ValueError as e:
            status, sid = ["no-text", str(e)], None
        failed += status[0] != "ok"
        print(f"{ident} -> {sid}: " + "; ".join(status), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
