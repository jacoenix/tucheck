from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .checker import check_pair
from .csvio import CONFLICT_FIELD, HITS_FIELD, LEGACY_CONFLICT_FIELDS, LEGACY_HITS_FIELDS, LEGACY_REASON_FIELDS
from .models import PairRow


def _format_hits(result) -> str:
    if not result.hits:
        return ''
    return ' || '.join(hit.url for hit in result.hits)


def enrich_rows(rows: list[dict[str, str]], pairs: list[PairRow]) -> list[dict[str, str]]:
    pair_keys = [
        (pair.applicant_first, pair.applicant_last, pair.juror_first, pair.juror_last)
        for pair in pairs
    ]
    unique_keys: list[tuple[str, str, str, str]] = list(dict.fromkeys(pair_keys))

    def run_check(key: tuple[str, str, str, str]):
        applicant_first, applicant_last, juror_first, juror_last = key
        return check_pair(PairRow(applicant_first, applicant_last, juror_first, juror_last))

    if len(unique_keys) <= 1:
        result_map = {key: run_check(key) for key in unique_keys}
    else:
        workers = min(6, len(unique_keys))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix='paircheck-batch') as executor:
            results = list(executor.map(run_check, unique_keys))
        result_map = dict(zip(unique_keys, results, strict=True))

    out: list[dict[str, str]] = []
    for row, key in zip(rows, pair_keys, strict=True):
        result = result_map[key]
        new_row = {k: v for k, v in dict(row).items() if k not in LEGACY_CONFLICT_FIELDS + LEGACY_REASON_FIELDS + LEGACY_HITS_FIELDS}
        new_row[CONFLICT_FIELD] = result.conflict
        new_row[HITS_FIELD] = _format_hits(result)
        out.append(new_row)
    return out
