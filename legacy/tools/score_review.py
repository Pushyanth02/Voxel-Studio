"""Tally exported human votes against the private key kept by the project owner."""
import argparse
import json
from pathlib import Path
from pipeline.comparison import score
from pipeline.timeline import read


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("key",type=Path)
    cli.add_argument("ballots",nargs="*",type=Path)
    args=cli.parse_args()
    print(json.dumps(score(read(args.key),[read(p) for p in args.ballots]),indent=2))


if __name__=="__main__":
    main()
