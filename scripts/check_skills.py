#!/usr/bin/env python3
"""Lint the marketplace: plugin manifests, skills and agents.

  check_skills.py [--root DIR] [--strict]

Errors: a manifest without name = directory, description or semver version; a skill or agent without frontmatter
`name` (= its directory or file name, lowercase-hyphen, <= 64 chars) or `description` (<= 1024 chars; a skill's
starts "Use "); unknown skill frontmatter keys; a SKILL.md over 500 lines; a relative link that does not resolve; a
file in a skill's directory that SKILL.md never mentions by relative path or whole file name (the model cannot find
it); a plugin agent key that plugin subagents ignore (hooks, mcpServers, permissionMode, initialPrompt); a name used twice.
Warnings: unknown agent frontmatter keys, a SKILL.md over 300 lines, no `## Gotchas`
section, prose lines over 120 characters (tables, code, frontmatter and lines with a URL excepted). --strict turns
warnings into errors.

Stdout: one line per finding, then ERRORS=<n> WARNINGS=<n>. Exit 0 clean, 1 with errors.
System Python 3, standard library. Idea from cms-ml/marketplace scripts/marketplace.py (MIT); written for this repo.
"""
import argparse
import json
import os
import re
import sys

NAME_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SEMVER_RE = re.compile(r"\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?")
LINK_RE = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")
# Claude Code skill and subagent frontmatter (code.claude.com/docs: skills, sub-agents), plus the Agent Skills spec's
# license, compatibility and metadata.
SKILL_KEYS = {"name", "description", "when_to_use", "argument-hint", "arguments", "disable-model-invocation",
              "user-invocable", "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent", "background",
              "hooks", "paths", "shell", "license", "compatibility", "metadata"}
AGENT_KEYS = {"name", "description", "tools", "disallowedTools", "model", "maxTurns", "autoCompactWindow", "skills",
              "memory", "background", "omitClaudeMd", "effort", "isolation", "color", "experimental"}
PLUGIN_AGENT_IGNORED = {"hooks", "mcpServers", "permissionMode", "initialPrompt"}  # ignored in plugin subagents (docs)
WARN_LINES, MAX_LINES, MAX_DESC, MAX_LINE = 300, 500, 1024, 120


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    """(dict of top-level keys, body) of a `---` block; values are the raw rest of the line."""
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if not m:
        return None, text
    meta = {}
    for line in m.group(1).splitlines():
        km = re.match(r"([A-Za-z][\w-]*):\s*(.*)$", line)
        if km:
            meta[km.group(1)] = km.group(2).strip().strip("'\"")
    return meta, text[m.end():]


class Lint:
    def __init__(self, root):
        self.root, self.findings, self.names = root, [], {}

    def add(self, level, path, msg):
        self.findings.append((level, os.path.relpath(path, self.root), msg))

    def name_and_description(self, path, meta, expected, keys, skill=True):
        for k in sorted(set(meta) - keys):
            if not skill and k in PLUGIN_AGENT_IGNORED:
                self.add("ERROR", path, f"frontmatter key {k!r} is ignored in plugin subagents")
            else:
                self.add("ERROR" if skill else "WARN", path, f"unknown frontmatter key {k!r}")
        name, desc = meta.get("name", ""), meta.get("description", "")
        if name != expected:
            self.add("ERROR", path, f"name {name!r} must equal {expected!r}")
        elif len(name) > 64 or not NAME_RE.fullmatch(name):
            self.add("ERROR", path, f"name {name!r}: lowercase letters, digits and single hyphens, <= 64 chars")
        if not desc:
            self.add("ERROR", path, "frontmatter 'description' is required")
        else:
            if len(desc) > MAX_DESC:
                self.add("ERROR", path, f"description is {len(desc)} chars (max {MAX_DESC})")
            if skill and not desc.startswith("Use "):
                self.add("ERROR", path, "description must start with 'Use ' (when to use it)")
        if name in self.names:
            self.add("ERROR", path, f"name {name!r} also used by {self.names[name]}")
        self.names.setdefault(name, os.path.relpath(path, self.root))

    def prose(self, path, body):
        fence = False
        for n, line in enumerate(body.splitlines(), 1):
            if line.lstrip().startswith("```"):
                fence = not fence
                continue
            if fence or line.lstrip().startswith("|") or "://" in line:
                continue
            if len(line) > MAX_LINE:
                self.add("WARN", path, f"line {n} of the body has {len(line)} chars (max {MAX_LINE})")

    def skill(self, d):
        path = os.path.join(d, "SKILL.md")
        if not os.path.isfile(path):
            self.add("ERROR", d, "skill directory without SKILL.md")
            return
        text = read(path)
        meta, body = frontmatter(text)
        if meta is None:
            self.add("ERROR", path, "no frontmatter")
            return
        self.name_and_description(path, meta, os.path.basename(d), SKILL_KEYS)
        n = len(text.splitlines())
        if n > MAX_LINES:
            self.add("ERROR", path, f"{n} lines (max {MAX_LINES}): move detail into references/")
        elif n > WARN_LINES:
            self.add("WARN", path, f"{n} lines (target <= {WARN_LINES})")
        if not re.search(r"^## Gotchas\s*$", body, re.M):
            self.add("WARN", path, "no '## Gotchas' section")
        for target in sorted(set(LINK_RE.findall(body))):
            if not re.match(r"[a-z]+:", target) and not os.path.exists(os.path.join(d, target)):
                self.add("ERROR", path, f"broken relative link: {target}")
        for dirpath, dirnames, files in os.walk(d):
            dirnames[:] = [x for x in dirnames if x != "__pycache__"]
            for f in files:
                rel = os.path.relpath(os.path.join(dirpath, f), d)
                # the relative path, or the bare file name, as a whole token (tools are named in code spans)
                # a path may follow a `/` (${CLAUDE_SKILL_DIR}/scripts/x.py); a bare name may not (tools/a_x.py is not x.py)
                token = lambda t, before: re.search(rf"(?<![\w.{before}-]){re.escape(t)}(?![\w.-])", body)  # noqa: E731
                if rel != "SKILL.md" and not token(rel, "") and not token(f, "/"):
                    self.add("ERROR", os.path.join(d, rel), "not mentioned in SKILL.md (unreachable to the model)")
        self.prose(path, body)

    def agent(self, path):
        meta, body = frontmatter(read(path))
        if meta is None:
            self.add("ERROR", path, "no frontmatter")
            return
        self.name_and_description(path, meta, os.path.basename(path)[:-3], AGENT_KEYS, skill=False)

    def plugin(self, d):
        mpath = os.path.join(d, ".claude-plugin", "plugin.json")
        try:
            m = json.loads(read(mpath))
        except (OSError, ValueError) as e:
            self.add("ERROR", mpath, f"unreadable manifest: {e}")
            return
        if m.get("name") != os.path.basename(d):
            self.add("ERROR", mpath, f"name {m.get('name')!r} must equal the directory name {os.path.basename(d)!r}")
        if not m.get("description"):
            self.add("ERROR", mpath, "description is required")
        if not SEMVER_RE.fullmatch(str(m.get("version", ""))):
            self.add("ERROR", mpath, f"version {m.get('version')!r} is not semver")
        skills = os.path.join(d, "skills")
        for s in sorted(os.listdir(skills)) if os.path.isdir(skills) else []:
            if os.path.isdir(os.path.join(skills, s)):
                self.skill(os.path.join(skills, s))
        agents = os.path.join(d, "agents")
        for a in sorted(os.listdir(agents)) if os.path.isdir(agents) else []:
            if a.endswith(".md"):
                self.agent(os.path.join(agents, a))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)
    lint = Lint(os.path.abspath(a.root))
    plugins = os.path.join(lint.root, "plugins")
    for p in sorted(os.listdir(plugins)):
        if os.path.isdir(os.path.join(plugins, p)):
            lint.plugin(os.path.join(plugins, p))
    if a.strict:
        lint.findings = [("ERROR", p, m) for _, p, m in lint.findings]
    for level, path, msg in lint.findings:
        print(f"{level:5} {path}: {msg}")
    errors = sum(level == "ERROR" for level, _, _ in lint.findings)
    print(f"ERRORS={errors} WARNINGS={len(lint.findings) - errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
