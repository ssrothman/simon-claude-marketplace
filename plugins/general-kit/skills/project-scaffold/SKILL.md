---
name: project-scaffold
description: Use when setting up a new research or analysis project for Claude Code, or adopting the general-kit conventions in an existing one - the CLAUDE.md with its Project roles table (the paths every general-kit and cms-kit skill reads), journals, questions file, plans, the safe-command hook rules, and enabling the plugins in project settings. Also when a study changes and the roles table must follow.
---

# Project scaffold

Templates are in this plugin's `templates/` directory (`${CLAUDE_PLUGIN_ROOT}/templates/`).

## New project
1. **CLAUDE.md** from `templates/CLAUDE.md`: fill the overview, the *Project roles* table and the environments; delete
   rows and sections that do not apply. Ask the user for anything not evident from the repository (authorship, model
   choices, commit rules); never invent policies.
2. **Files** the roles name, created when first needed: the status file, `JOURNAL.md` (`templates/JOURNAL.md`), the
   questions file (`templates/QUESTIONS.md`), `planning/` (`templates/plan.md`), `reviews/`. `.gitignore` entries for
   plots, figures, caches and LaTeX intermediates.
3. **Plugins** in `.claude/settings.json`:
   ```json
   {
     "extraKnownMarketplaces": {
       "simon-claude-marketplace": {"source": {"source": "github", "repo": "ssrothman/simon-claude-marketplace"}}
     },
     "enabledPlugins": {"general-kit@simon-claude-marketplace": true}
   }
   ```
   A plugin enabled only in project settings is not fetched: each clone runs
   `claude plugin install general-kit@simon-claude-marketplace --scope project` once (put this in the README).
4. **Safe commands** (optional): `.claude/safe_commands.json` from `templates/safe_commands.example.json`, listing
   only commands that cannot submit, delete or overwrite anything (dry runs, status, tests, builds). The format is in
   the docstring of `hooks/safe_commands.py`. Without the file the hook does nothing.
5. **Documentation check** (optional): `templates/check_docs.py` copied to `tools/`, with its lists of documents and
   script directories edited, and `templates/pre-commit` to `.githooks/` (`git config core.hooksPath .githooks` once
   per clone). It fails a commit when a path or CLAUDE.md section named in the documentation does not exist, a
   generated file has no generator, or a script is missing from its README table.
6. **Project skills** in `.claude/skills/<name>/` for what is specific to the project (its tools, permissions,
   measured job sizes, frozen content). They reference the plugin skills by name (`general-kit:batch-jobs`) and add
   only what differs; plugin skills cannot be included or extended otherwise.

## When the study changes
Update the *Project roles* table and every code pointer listed under it in the same change; skills refer to roles, so
nothing else moves.

## Gotchas
None recorded yet.
