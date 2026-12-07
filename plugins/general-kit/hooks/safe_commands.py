#!/usr/bin/env python3
"""PreToolUse hook (Bash): approves the commands a project lists as safe to run without asking, in cases prefix
permission rules cannot express ("has --dryrun", "no --resubmit"). Anything else gets no decision and goes through the
normal permission flow; without a rules file the hook does nothing.

Rules: $CLAUDE_PROJECT_DIR/.claude/safe_commands.json (paths relative to the project root, `~` expanded):
  setup     literal setup commands allowed as extra `&&` segments (environment activation, cmsenv, ...)
  env       names (regexes) of VAR=value prefixes allowed before a command
  pipeTo    commands the output may be piped into (with flags only, e.g. head, tail, grep)
  unittest  true: `python3 -m unittest ...` run inside the project, every argument resolving inside it
  latexmk   {"rc": path}: latexmk run inside the project on .tex files inside it, with no rc option or `-r` this rc
  gitPull   repositories for which `git -C <repo> pull` is allowed
  scripts   {project-relative script: rule}; rule keys, all optional and combined with "and":
              require     flags that must appear verbatim
              forbid      flags that must not appear: a long flag also as an argparse abbreviation, a short flag
                          (`-r`) also inside clustered short options; list a script's short alias separately
              onlyValues  {flag: [allowed values]} for every occurrence of the flag (same matching as forbid; a
                          short flag clustered after another short option is never approved)
              anyOf       [rule, ...] of which at least one must hold
              subcommands {name: rule}: the first argument must be one of them, its rule checks the rest
A command is approved when every `&&` segment is a setup command, `cd <dir>`, or an allowed command, and at least one
is an allowed command; `;`, redirections, substitutions and newlines are never approved.
"""
import json
import os
import re
import shlex
import sys


def inside(path, root):
    return path == root or path.startswith(root + os.sep)


def short(a):
    return a.startswith('-') and not a.startswith('--') and len(a) > 1


def has(args, flag):
    """args contain flag: a long flag or an argparse abbreviation of it, or a short flag alone or clustered."""
    for a in args:
        if flag.startswith('--'):
            name = a.split('=', 1)[0]
            if name.startswith('--') and len(name) > 2 and flag.startswith(name):
                return True
        elif short(a) and flag[1:] in a[1:]:
            return True
    return False


def values(args, flag):
    """Values given to flag; None where a clustered short option makes the value ambiguous."""
    out = []
    for i, a in enumerate(args):
        nxt = args[i + 1] if i + 1 < len(args) else ''
        if flag.startswith('--'):
            name, eq, v = a.partition('=')
            if name.startswith('--') and len(name) > 2 and flag.startswith(name):
                out.append(v if eq else nxt)
        elif short(a) and flag[1:] in a[1:]:
            out.append((a[2:] or nxt) if a[1:].startswith(flag[1:]) else None)
    return out


def ruleOk(rule, args):
    ok = (all(f in args for f in rule.get('require', []))
          and not any(has(args, f) for f in rule.get('forbid', []))
          and all(v in allowed for f, allowed in rule.get('onlyValues', {}).items() for v in values(args, f))
          and (not rule.get('anyOf') or any(ruleOk(r, args) for r in rule['anyOf'])))
    if ok and 'subcommands' in rule:
        return bool(args) and args[0] in rule['subcommands'] and ruleOk(rule['subcommands'][args[0]], args[1:])
    return ok


class Rules:
    def __init__(self, root, cfg):
        self.root = root
        path = lambda p: os.path.realpath(os.path.join(root, os.path.expanduser(p)))
        self.setup = cfg.get('setup', [])
        env = cfg.get('env', [])
        self.env = re.compile(r'(%s)=[\w./:-]*$' % '|'.join(env)) if env else None
        self.pipeTo = set(cfg.get('pipeTo', []))
        self.unittest = bool(cfg.get('unittest'))
        self.latexmkrc = path(cfg['latexmk']['rc']) if 'latexmk' in cfg else None
        self.gitPull = {path(p) for p in cfg.get('gitPull', [])}
        self.scripts = {path(p): rule for p, rule in cfg.get('scripts', {}).items()}

    def command(self, words, cwd):
        while words and self.env and self.env.match(words[0]):
            words = words[1:]
        if not words:
            return False
        cmd, args = words[0], words[1:]
        if cmd in ('python3', 'python'):
            if args[:2] == ['-m', 'unittest']:
                return self.unittest and self.unittestOk(args[2:], cwd)
            if not args or args[0].startswith('-'):
                return False
            cmd, args = args[0], args[1:]
        elif '/' not in cmd:
            if cmd == 'latexmk':
                return self.latexmk(args, cwd)
            if cmd == 'git':
                return (len(args) == 3 and args[0] == '-C' and args[2] == 'pull'
                        and os.path.realpath(os.path.join(cwd, os.path.expanduser(args[1]))) in self.gitPull)
            return False
        rule = self.scripts.get(os.path.realpath(os.path.join(cwd, os.path.expanduser(cmd))))
        return rule is not None and ruleOk(rule, args)

    def within(self, cwd, arg):
        return inside(os.path.realpath(os.path.join(cwd, os.path.expanduser(arg))), self.root)

    def unittestOk(self, args, cwd):
        """Every argument that could name a path (module, file, discover directory, option value) is inside the root;
        unittest imports whatever they point to."""
        if not inside(cwd, self.root):
            return False
        for a in args:
            if a.startswith('--'):
                values = [a.partition('=')[2]]
            elif a.startswith('-'):
                values = [a[i:] for i in range(2, len(a))]      # clustered flags: any suffix can be an option's value
            else:
                values = [a]
            if any(v and v != 'discover' and not self.within(cwd, v) for v in values):
                return False
        return True

    def latexmk(self, args, cwd):
        if self.latexmkrc is None or not inside(cwd, self.root):
            return False
        i = 0
        while i < len(args):
            a = args[i]
            if a == '-r' and i + 1 < len(args) and os.path.realpath(os.path.join(cwd, args[i + 1])) == self.latexmkrc:
                i += 2
                continue
            if not (a in ('-c', '-C', '-g') or (a.endswith('.tex') and not a.startswith('-') and self.within(cwd, a))):
                return False
            i += 1
        return True

    def pipe(self, words):
        return bool(words) and words[0] in self.pipeTo and all(
            not w.startswith('-') or re.match(r'-[\w-]+$', w) for w in words)

    def approved(self, command, cwd):
        if '\n' in command:
            return False
        for text in self.setup:
            command = command.replace(text, ' __setup__ ')
        if '$' in command or '`' in command:
            return False
        try:
            lex = shlex.shlex(command, posix=True, punctuation_chars=True)
            lex.whitespace_split = True
            tokens = list(lex)
        except ValueError:
            return False
        segments, cur = [], [[]]
        for t in tokens:
            if t == '&&':
                segments.append(cur)
                cur = [[]]
            elif t == '|':
                cur.append([])
            elif t == '>&' and cur[-1][-1:] == ['2']:
                cur[-1].pop()
                cur[-1].append('__2>&__')
            elif re.fullmatch(r'[();<>&|]+', t):
                return False
            else:
                cur[-1].append(t)
        segments.append(cur)
        main = 0
        for seg in segments:
            head = seg[0]
            while '__2>&__' in head:
                k = head.index('__2>&__')
                if head[k + 1:k + 2] != ['1']:
                    return False
                head = head[:k] + head[k + 2:]
            if len(seg) > 1 and not all(self.pipe(p) for p in seg[1:]):
                return False
            if head == ['__setup__']:
                continue
            if len(head) == 2 and head[0] == 'cd':
                cwd = os.path.realpath(os.path.join(cwd, os.path.expanduser(head[1])))
                continue
            if not self.command(head, cwd):
                return False
            main += 1
        return main >= 1


def main():
    event = json.load(sys.stdin)
    if event.get('tool_name') != 'Bash':
        return
    root = os.environ.get('CLAUDE_PROJECT_DIR')
    if not root:
        return
    root = os.path.realpath(root)
    try:
        with open(os.path.join(root, '.claude', 'safe_commands.json')) as f:
            rules = Rules(root, json.load(f))
    except FileNotFoundError:
        return
    command = event.get('tool_input', {}).get('command', '')
    cwd = os.path.realpath(event.get('cwd') or os.getcwd())
    if command and rules.approved(command, cwd):
        print(json.dumps({'hookSpecificOutput': {
            'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
            'permissionDecisionReason': 'general-kit safe_commands: listed in .claude/safe_commands.json'}}))


if __name__ == '__main__':
    main()
