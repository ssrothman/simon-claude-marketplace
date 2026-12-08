---
name: cms-datasets
description: Use when finding or inspecting CMS datasets - DAS queries with dasgoclient (dataset names, events, files, size, status, release, parents, configs, runs and lumis), where a dataset is on disk (rucio), the McM request behind an MC sample, the GlobalTag of a MiniAOD, certification JSONs and luminosity (brilcalc), and copying single files for local tests.
---

# CMS datasets

## Access
- Grid proxy: `voms-proxy-info -timeleft` (seconds); if short, ask the user to run `! voms-proxy-init -voms cms -valid
  192:00` (it asks for the pass phrase).
- `dasgoclient` is `/cvmfs/cms.cern.ch/common/dasgoclient`. Add `-json` for structured output. Quote dataset names in
  queries and reports exactly. A project may keep a DAS cache file for its scripts (*Project roles* in its `CLAUDE.md`).

## DAS queries
| Question | Query |
|---|---|
| datasets matching a pattern | `dataset=/TTto2L2Nu*/Run3Summer22EEMiniAODv4*/MINIAODSIM` (only VALID; `status=*` for all) |
| events, files, lumis, bytes | `summary dataset=<ds>` (`nevents`, `nfiles`, `nlumis`, `file_size`) |
| file list | `file dataset=<ds>` (LFNs); one file's events: `file file=<lfn> \| grep file.nevents` |
| CMSSW release, request names | `release dataset=<ds>`, `config dataset=<ds>` (task names carry the McM prepid) |
| parent / child | `parent dataset=<ds>`, `child dataset=<ds>` (premix AODSIM often has no recorded parent) |
| sites with replicas | `site dataset=<ds>` (tape too: *Gotchas*) |
| datasets of a run range | `dataset dataset=/Muon*/Run2022F*/MINIAOD`, then `run` per dataset |
| data runs and lumis | `run dataset=<ds>`; `file,run,lumi dataset=<ds> run=<r>`; `lumi file=<lfn>` (not `lumi dataset=... run=...`: *Gotchas*) |

Normalisation never uses DAS event counts: use the sum of generator weights over the jobs actually processed.

## Disk availability (rucio)
```
source /cvmfs/cms.cern.ch/rucio/setup-py3.sh; export RUCIO_ACCOUNT=$USER
rucio replica list dataset cms:<ds>          # per block: RSE, files found / total; *_Tape RSEs are not readable by jobs
rucio replica list file cms:<lfn>            # one file
rucio rule list --did cms:<ds>               # who keeps it where, and until when
```
A dataset only on tape (or only at sites whose stage-out fails) needs a disk rule: creating one (`rucio rule add`) uses
quota and is visible to others, so ask first.

## MC request provenance (McM, public REST, no login)
- The request that produced a dataset: `curl -s https://cms-pdmv-prod.web.cern.ch/mcm/public/restapi/requests/produces<ds>`
  (prepid, campaign, `input_dataset`, `member_of_chain`, `generator_parameters`, `fragment`); by prepid:
  `.../requests/get/<prepid>`.
- Walking `input_dataset` upwards stops at the DRPremix request (no recorded input), so the generator-level request
  (generator cross section and filter efficiency) is not reachable through the public API; McM search, XSDB and
  chained requests need CERN SSO (ask the user), or use the GEN group documentation (pog-recommendations mirrors).
  Generator cross sections are LO/NLO generator values, not a normalisation: normalisations cite their source.

## GlobalTag and provenance
- Central MC: the GT is in the dataset name (`130X_mcRun3_2022_realistic_postEE_v6`).
- Data: from the file, inside cmsenv: `edmProvDump root://cmsxrootd.fnal.gov/<lfn> | grep "globaltag:"`. Every process
  of the history (HLT, RECO, PAT) has its own, listed in processing order; the MiniAOD GT is the PAT one, the last
  non-empty. `edmProvDump` also shows the processing history and a collection's producing modules and parameters.

## Certification and luminosity
- Golden JSONs: `/cvmfs/cms-griddata.cern.ch/cat/metadata/DC/Collisions<YY>/<date>/`; pin a dated directory, never
  `latest/`.
- brilcalc (brilws, e.g. `pip install --user brilws` with the brilconda Python):
  `export PATH=$HOME/.local/bin:/cvmfs/cms-bril.cern.ch/brilconda310/bin:$PATH`, then
  `brilcalc lumi -c web -u /fb --normtag /cvmfs/cms-bril.cern.ch/cms-lumi-pog/Normtags/normtag_PHYSICS.json -i <json>`,
  with `-i` the golden JSON or the processed-lumis JSON of a production.

## Gotchas
- brilcalc fails with "Failed to find data table" for a year that `normtag_PHYSICS` does not cover yet. The PPD
  per-year Run 3 recommendations (linked from the PdmV Run 3 analysis TWiki) then say to run brilcalc without
  `--normtag` (online luminosity); the document says so. Public Google Slides text: `curl -sL
  https://docs.google.com/presentation/d/<id>/export/txt`.
- `lumi dataset=<ds> run=<r>` fails with a DAS parser error: query `file,run,lumi dataset=<ds> run=<r>` or
  `lumi file=<lfn>`.
- `site dataset=<ds>` lists tape sites too; jobs cannot read `*_Tape` RSEs: check disk replicas with rucio.

## Copying files
`xrdcp root://cmsxrootd.fnal.gov/<lfn> <scratch or a git-ignored test-data directory>` (any site via the redirector).
