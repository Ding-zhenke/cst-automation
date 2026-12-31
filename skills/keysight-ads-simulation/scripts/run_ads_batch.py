"""Run one explicitly approved ADS packet on the selected compute host."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ads_common import print_json
from run_circuit_simulation import run_circuit_simulation

# The plugin contains the exact same module beside this script.
if Path(__file__).with_name("ads_batch.py").is_file():
    from ads_batch import execute
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from cst_automation.ads_batch import execute


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--resource", required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args(argv)
    report = execute(**vars(args), runner=run_circuit_simulation)
    print_json(report)
    return 2 if report["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
