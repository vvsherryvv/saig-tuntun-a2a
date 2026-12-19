"""Run metered six-module audits. Each case creates its own disposable database."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    root = Path(__file__).resolve().parents[1]
    output = args.output or Path(tempfile.mkdtemp(prefix="tuntun-jury-"))
    if args.output:
        output.mkdir(parents=True, exist_ok=False)
    failures = []
    for iteration in range(1, args.rounds + 1):
        for test in ("topic_switch", "jury_memory"):
            log = output / f"{iteration}-{test}.txt"
            with log.open("w", encoding="utf-8") as f:
                result = subprocess.run(
                    [sys.executable, f"tests/{test}_live.py"],
                    cwd=root,
                    env={**os.environ, "GENERATE_QUESTIONS": "1"},
                    stdout=f,
                    stderr=subprocess.STDOUT,
                )
            print("FAIL" if result.returncode else "PASS", log, flush=True)
            if result.returncode:
                failures.append(str(log))
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
