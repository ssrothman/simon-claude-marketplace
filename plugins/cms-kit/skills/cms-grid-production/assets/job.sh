#!/bin/bash
# LPC HTCondor job wrapper (template). Args: JOBID INPUTS(comma-separated root:// URLs) OUTDIR(root:// URL).
# Exit codes: 90 bad OUTDIR, 91 payload wrote no output, 92 stage-out failed, 93 no CMSSW area in the tarball;
# other non-zero: the payload's.
# Adapted from cms-ml/marketplace lpc-condor/assets/job.sh:
# Copyright (c) 2026 cms-ml, MIT License (full text in cms-kit's VENDORED-LICENSES.md).
set -eo pipefail                              # no -u: the LCG setup.sh reads unset variables
JOBID="$1"; INPUTS="$2"; OUTDIR="$3"
case "$OUTDIR" in root://*) ;; *) echo "OUTDIR must be a root:// URL, got: '$OUTDIR'" >&2; exit 90;; esac
export USER=$(whoami)                         # empty on LPC workers
echo "job=${JOBID} host=$(hostname) os=$(cat /etc/redhat-release) start=$(date -u +%FT%TZ)"

ENV_MODE="${ENV_MODE:-lcg}"
if [ "$ENV_MODE" = "lcg" ]; then
  source /cvmfs/sft.cern.ch/lcg/views/LCG_109/x86_64-el9-gcc15-opt/setup.sh
elif [ "$ENV_MODE" = "cmssw" ]; then
  # a compiled CMSSW area, tarred and copied to EOS before submitting
  : "${CMSSW_TARBALL:?set CMSSW_TARBALL=root://cmseos.fnal.gov//store/user/<you>/CMSSW_X.tgz}"
  source /cvmfs/cms.cern.ch/cmsset_default.sh
  xrdcp -s "$CMSSW_TARBALL" cmssw.tgz
  tar -xf cmssw.tgz && rm cmssw.tgz
  # a glob, not `tar -t | head`: under pipefail head's early exit fails the job (SIGPIPE, 141)
  areas=(CMSSW_*/)
  [ -d "${areas[0]}" ] || { echo "no CMSSW_* directory in $CMSSW_TARBALL" >&2; exit 93; }
  cd "${areas[0]}src"
  scramv1 b ProjectRename >/dev/null          # relink the compiled area; no compilation on the worker
  eval "$(scramv1 runtime -sh)"
  cd - >/dev/null
fi                                            # ENV_MODE=none: the container (+ApptainerImage) has the software
export PYTHONNOUSERSITE=1

# Contract: payload.py --inputs <URLs> --output <name> writes exactly that one file.
OUTFILE="output_${JOBID}.${OUT_EXT:-root}"
python3 payload.py --inputs "$INPUTS" --output "$OUTFILE"
[ -s "$OUTFILE" ] || { echo "payload wrote no $OUTFILE" >&2; exit 91; }

# eos.atomic: the file appears under its name only when complete, so a check never sees half a file.
for attempt in 1 2 3; do
  xrdcp -f "$OUTFILE" "${OUTDIR}/${OUTFILE}?eos.atomic=1" && { rm -f "$OUTFILE"; echo "done job=${JOBID}"; exit 0; }
  echo "xrdcp attempt ${attempt} failed" >&2
  [ "$attempt" -lt 3 ] && sleep 30
done
echo "stage-out failed for ${OUTFILE}" >&2
exit 92
