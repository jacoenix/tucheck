from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook, load_workbook

from .models import PairRow

APPLICANT_FIRST_CANDIDATES = [
    'Vorname Bewerberin', 'Vorname Bewerber', 'Bewerber Vorname', 'Applicant First Name'
]
APPLICANT_LAST_CANDIDATES = [
    'Nachname Bewerbein', 'Nachname Bewerberin', 'Nachname Bewerber', 'Bewerber Nachname', 'Applicant Last Name'
]
JUROR_FIRST_CANDIDATES = [
    'Vorname Juror', 'Juror Vorname', 'Juror First Name'
]
JUROR_LAST_CANDIDATES = [
    'Nachname Juror', 'Juror Nachname', 'Juror Last Name'
]

CONFLICT_FIELD = 'Befangenheit'
HITS_FIELD = 'Treffer'
LEGACY_CONFLICT_FIELDS = ['Befangenheit Ja/Nein']
LEGACY_REASON_FIELDS = ['Wenn Ja - Weshalb - Link zu Projekt/Publikation etc']
LEGACY_HITS_FIELDS = ['Alle gemeinsamen reposiTUm-Treffer']


def _pick(headers: list[str], candidates: Iterable[str]) -> str:
    for candidate in candidates:
        if candidate in headers:
            return candidate
    raise KeyError(f'Could not find any of: {list(candidates)}')


def _build_pairs(rows: list[dict[str, str]], headers: list[str]) -> list[PairRow]:
    af = _pick(headers, APPLICANT_FIRST_CANDIDATES)
    al = _pick(headers, APPLICANT_LAST_CANDIDATES)
    jf = _pick(headers, JUROR_FIRST_CANDIDATES)
    jl = _pick(headers, JUROR_LAST_CANDIDATES)
    pairs = []
    for row in rows:
        clean = {str(k): str(v or '') for k, v in row.items()}
        pairs.append(PairRow(clean[af].strip(), clean[al].strip(), clean[jf].strip(), clean[jl].strip(), clean))
    return pairs


def _read_pairs_csv(path: str | Path) -> tuple[list[dict[str, str]], list[PairRow], list[str]]:
    with open(path, 'r', encoding='utf-8-sig', newline='') as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=';,\t,')
        reader = csv.DictReader(f, dialect=dialect)
        headers = reader.fieldnames or []
        rows = [{str(k): str(v or '') for k, v in row.items()} for row in reader]
    return rows, _build_pairs(rows, headers), headers


def _read_pairs_xlsx(path: str | Path) -> tuple[list[dict[str, str]], list[PairRow], list[str]]:
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    headers = [str(c.value or '').strip() for c in ws[1] if str(c.value or '').strip()]
    rows: list[dict[str, str]] = []
    for r in range(2, ws.max_row + 1):
        row = {}
        empty = True
        for idx, header in enumerate(headers, start=1):
            value = ws.cell(r, idx).value
            text = '' if value is None else str(value)
            row[header] = text
            if text.strip():
                empty = False
        if not empty:
            rows.append(row)
    return rows, _build_pairs(rows, headers), headers


def read_pairs(path: str | Path) -> tuple[list[dict[str, str]], list[PairRow], list[str]]:
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
        return _read_pairs_xlsx(path)
    return _read_pairs_csv(path)


def _prepare_headers(headers: list[str]) -> list[str]:
    headers = [h for h in list(headers) if h not in LEGACY_CONFLICT_FIELDS + LEGACY_REASON_FIELDS + LEGACY_HITS_FIELDS]
    if CONFLICT_FIELD not in headers:
        headers.append(CONFLICT_FIELD)
    if HITS_FIELD not in headers:
        headers.append(HITS_FIELD)
    return headers


def _write_pairs_csv(path: str | Path, headers: list[str], rows: list[dict[str, str]]) -> None:
    headers = _prepare_headers(headers)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=headers, delimiter=';')
        writer.writeheader()
        writer.writerows(rows)


def _write_pairs_xlsx(path: str | Path, headers: list[str], rows: list[dict[str, str]]) -> None:
    headers = _prepare_headers(headers)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Checked pairs'
    ws.append(headers)
    for row in rows:
        ws.append([row.get(h, '') for h in headers])
    wb.save(path)


def write_pairs(path: str | Path, headers: list[str], rows: list[dict[str, str]]) -> None:
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
        _write_pairs_xlsx(path, headers, rows)
    else:
        _write_pairs_csv(path, headers, rows)
