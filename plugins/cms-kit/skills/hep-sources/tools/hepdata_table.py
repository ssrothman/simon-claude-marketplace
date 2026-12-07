"""Print HEPData tables (the JSON hepdata_fetch.py caches) as markdown, values and errors verbatim.

Usage:
  python3 hepdata_table.py <table.json> [<table.json> ...] [--match TEXT]
For each table: its name, location (figure or table of the paper), description, the qualifiers of each dependent
column, then one line per point: the independent variables (bin low–high or value) and each dependent variable with
its errors by label. Values are copied as strings, never converted. Save the output next to the tables
(`> <cache>/<id>/hepdata/tables.md`): a note quotes a point's line, and quotecheck.py finds it there. --match keeps
points whose line contains TEXT. System Python 3, standard library.
"""
import argparse
import json
import sys


def _x(v):
    if "low" in v and "high" in v:
        return f"{v['low']}–{v['high']}"
    return str(v.get("value", ""))


def _err(e):
    label = e.get("label", "")
    if "symerror" in e:
        val = f"±{e['symerror']}"
    elif "asymerror" in e:
        a = e["asymerror"]
        val = f"+{a.get('plus', '')}/{a.get('minus', '')}"
    else:
        val = "?"
    return f"{label} {val}".strip()


def _expand(items):
    return [i for i in items for _ in range(int(i.get("colspan", 1) or 1))]


def columns(table):
    """(x names, y names, {qualifier: [value per y column]}); names fall back to x0.. / y0.. if headers do not fit."""
    values = table.get("values", [])
    nx = len(values[0]["x"]) if values else 0
    ny = max((len(v["y"]) for v in values), default=0)
    names = [h["name"] for h in _expand(table.get("headers", []))]
    if len(names) != nx + ny:
        names = [f"x{i}" for i in range(nx)] + [f"y{i}" for i in range(ny)]
    quals = {}
    for name, items in (table.get("qualifiers") or {}).items():
        vals = [str(q.get("value", "")) for q in _expand(items)]
        quals[name] = vals if len(vals) == ny else [", ".join(vals)] * ny
    return names[:nx], _unique_labels(names[nx:], quals), quals


def _unique_labels(names, quals):
    """Same-named columns get the qualifier values that differ among them; '#j' (column number) if still not unique."""
    labels = list(names)
    for n in set(names):
        cols = [j for j, m in enumerate(names) if m == n]
        if len(cols) < 2:
            continue
        differing = [v for v in quals.values() if len({v[j] for j in cols}) > 1]
        for j in cols:
            labels[j] = f"{n} ({', '.join(v[j] for v in differing)})" if differing else n
        if len({labels[j] for j in cols}) < len(cols):
            for j in cols:
                labels[j] = f"{labels[j]} #{j + 1}"
    return labels


def point_lines(table):
    """One line per point: '<x name> <bin>, ...: <y name> = <value> (<errors>); ...'."""
    xn, yn, _ = columns(table)
    out = []
    for v in table.get("values", []):
        xs = ", ".join(f"{n} {_x(x)}" for n, x in zip(xn, v["x"]))
        ys = []
        for n, y in zip(yn, v["y"]):
            errs = "; ".join(_err(e) for e in y.get("errors", []))
            ys.append(f"{n} = {y.get('value', '')}" + (f" ({errs})" if errs else ""))
        out.append(f"- {xs}: " + "; ".join(ys))
    return out


def render(table, match=None):
    lines = [f"## {table.get('name', '')}"]
    if table.get("location"):
        lines.append(f"Location: {table['location']}")
    if table.get("description"):
        lines.append(" ".join(str(table["description"]).split()))
    _, yn, quals = columns(table)
    for j, n in enumerate(yn):
        q = "; ".join(f"{k}: {v[j]}" for k, v in quals.items())
        lines.append(f"Column {n}" + (f" [{q}]" if q else ""))
    lines.append("")
    lines += [l for l in point_lines(table) if match is None or match in l]
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tables", nargs="+")
    p.add_argument("--match")
    a = p.parse_args(argv)
    for path in a.tables:
        with open(path, encoding="utf-8") as f:
            print(render(json.load(f), a.match))


if __name__ == "__main__":
    sys.exit(main())
