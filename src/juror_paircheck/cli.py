from __future__ import annotations

import argparse
from pathlib import Path

from .csvio import read_pairs, write_pairs
from .processor import enrich_rows


def main() -> None:
    parser = argparse.ArgumentParser(description='Pairwise juror conflict checker using reposiTUm')
    parser.add_argument('input_csv')
    parser.add_argument('--output', required=False)
    args = parser.parse_args()

    input_path = Path(args.input_csv)
    output_path = Path(args.output) if args.output else input_path.with_name(input_path.stem + '.checked' + input_path.suffix)

    rows, pairs, headers = read_pairs(input_path)
    enriched = enrich_rows(rows, pairs)

    write_pairs(output_path, headers, enriched)
    print(output_path)
