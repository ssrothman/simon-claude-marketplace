---
name: pog-recommendations
description: Use whenever choosing, implementing, checking or citing a CMS POG recommendation - object IDs, isolation, energy/momentum corrections and smearing, scale factors, JEC/JER, jet ID and veto maps, MET filters, pileup weights, triggers - or picking a correctionlib file version; also for reading local mirrors of the POG documentation, refreshing them, and recording questions for a POG.
---

# POG recommendations

## Sources, in order
1. **Local mirrors** of the POG documentation (location: *Project roles* in the project's `CLAUDE.md`, e.g.
   `~/nobackup/cms-wikis/`). CMS-internal content: never commit, publish or paste it into anything outside the machine;
   quote only the lines needed.
   - Git mirrors of the GitLab doc repositories (`docs/` markdown), e.g. `muo-wiki`, `egmdocs`, `gen_documentation`,
     `cms-ppd`, `cms-analysis-corrections` (which correctionlib file and key per era): `git -C <mirror> pull` before
     relying on one, and report the commit read (`git -C <mirror> log -1 --format='%h %cs'`).
   - Crawled sites (e.g. the JME docs): report the fetch date; ask the user to refresh when it matters and the crawl
     is old (it needs their SSO).
2. **The correction file itself:** `correction summary <file>` (correctionlib) shows every correction, its inputs,
   ranges and source (often a twiki revision).
3. **Twiki pages** and anything else behind CERN SSO: ask the user (it needs their credentials or one-time code). On a
   machine with another Kerberos realm (e.g. FNAL LPC), get the CERN ticket into a separate cache so the local one is
   kept: `kinit -c FILE:$HOME/.krb5cc_cern <user>@CERN.CH`, then use `KRB5CCNAME=FILE:$HOME/.krb5cc_cern` for the SSO
   tool (*Gotchas* for its failure modes).

## Correction files
- Path: `/cvmfs/cms-griddata.cern.ch/cat/metadata/<POG>/<era-campaign>/<YYYY-MM-DD>/<file>.json.gz`. Always pin a dated
  directory; never `latest/` (it changes under running productions) and never a branch-named directory.
- **Version check** whenever a correction is touched (and on request): `python3
  ${CLAUDE_SKILL_DIR}/scripts/pinned_corrections.py --scan <configuration files>` lists each pinned file with the
  newest dated directory of its POG and era that has it (STATUS current, newer-same, newer-differs, or
  absent-from-newest when the era's newest directory lacks the file: deleted, renamed or a partial release; latest/
  and undated pins are problems) and prints the `changes.md` of every newer directory. For newer-differs or
  absent-from-newest, diff the corrections (names and `version` fields; `correction summary` of both) and **report it
  to the user at the top of the reply, every time, and log it in the open-questions file** (*Project roles*). Never
  switch versions yourself: a switch changes physics outputs and needs a new production.

## Implementing a recommendation
- Cite the exact source (mirror path and commit or fetch date; twiki with `?rev=N`) in the code comment or
  configuration key that implements it, and in the document (technical-note skill).
- Every deviation from a recommendation is stated in the document with its reason; interim choices for unclear points
  go to the open-questions file.
- Ported tables and binnings get a test against the source; ported code gets a comparison with the POG reference
  implementation. A single constant cited at its use needs none.

## Questions for a POG
- One item per question in the open-questions file under the POG's heading: the question, what the code does
  meanwhile, and where the details are; long write-ups (evidence, events, files) get their own file.
- Draft only: contacting a POG (Mattermost, e-mail, GitLab issues) is the user's call. When answered, remove the item
  and record the answer in the relevant journal.

## Gotchas
- `auth-get-sso-cookie` silently saves a non-working cookie when an OTP is required. Cookies last about a day; a page
  containing `auth.cern.ch/auth/realms` means the login lapsed.
