"""Offline X1 follow-up. Real processing requires explicit post-review attestations."""

import argparse
import json
import os
from pathlib import Path

from x1_reliability import offline, results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("synthetic", "audit", "compare"))
    parser.add_argument("--blind-passes-complete", action="store_true")
    parser.add_argument("--supplement-complete", action="store_true")
    args = parser.parse_args(argv)
    digest = Path(__file__).with_name("x1_reliability") / "methods.json"
    if results.fingerprints() != json.loads(digest.read_text()):
        raise SystemExit("Methods differ from the study snapshot. Preserve both versions.")
    if args.action == "synthetic":
        print(json.dumps(results.synthetic(), sort_keys=True, indent=2))
    else:
        offline.run(args.action, args.blind_passes_complete, args.supplement_complete)


if __name__ == "__main__":
    os.umask(0o077)
    main()
