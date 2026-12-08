---
type: llm
weight: 2
---
PASS if the answer copies with xrdcp to a root:// URL of the eosuser instance (root://eosuser.cern.ch//eos/user/...), creates the directory first (xrdfs mkdir -p, or xrdcp --path), makes partial files invisible or removed (--posc, or eos.atomic=1), retries a few times, and verifies each copy by size and adler32 checksum (xrdfs query checksum against xrdadler32 or zlib.adler32), with the job exiting non-zero when the copy fails. FAIL if it writes through the /eos FUSE mount from the job, or does no verification beyond the exit code.
