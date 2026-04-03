from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook, load_workbook

from .models import AllocationPlan, ApplicantRecord, JurorRecord

APPLICANT_NAME_CANDIDATES = ['Name', 'Bewerber', 'Applicant']
APPLICANT_FIRST_CANDIDATES = ['Vorname', 'Vorname Bewerber', 'Vorname Bewerberin', 'First Name', 'Applicant First Name']
APPLICANT_LAST_CANDIDATES = ['Nachname', 'Nachname Bewerber', 'Nachname Bewerberin', 'Nachname Bewerbein', 'Last Name', 'Applicant Last Name']
APPLICANT_INSTITUTE_CANDIDATES = ['Institut', 'institut', 'Institute']
APPLICANT_STUDY_CANDIDATES = ['Studium', 'studium', 'Dissertationsgebiet', 'dissertationsgebiet', 'Study']
APPLICANT_TITLE_CANDIDATES = ['Titel der Diss', 'Titel der Dissertation', 'Dissertationstitel', 'Thema', 'thema', 'Titel', 'Title']

JUROR_NAME_CANDIDATES = ['Name', 'Juror', 'Reviewer']
JUROR_FIRST_CANDIDATES = ['Vorname', 'Vorname Juror', 'First Name', 'Juror First Name']
JUROR_LAST_CANDIDATES = ['Nachname', 'Nachname Juror', 'Last Name', 'Juror Last Name']
JUROR_INSTITUTE_CANDIDATES = ['Institut', 'Institute']
JUROR_EXPERTISE_CANDIDATES = ['Expertise', 'Fachgebiet', 'Keywords']


def _pick_optional(headers: list[str], candidates: list[str]) -> str | None:
    header_map = {header.casefold(): header for header in headers}
    for candidate in candidates:
        match = header_map.get(candidate.casefold())
        if match is not None:
            return match
    return None


def _split_name(name: str) -> tuple[str, str]:
    parts = [p for p in (name or '').replace(',', ' ').split() if p]
    if not parts:
        return '', ''
    if len(parts) == 1:
        return parts[0], ''
    return parts[0], ' '.join(parts[1:])


def _read_table(path: str | Path) -> tuple[list[dict[str, str]], list[str]]:
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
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
        return rows, headers

    with open(path, 'r', encoding='utf-8-sig', newline='') as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=';,\t,')
        reader = csv.DictReader(f, dialect=dialect)
        headers = reader.fieldnames or []
        rows = [{str(k): str(v or '') for k, v in row.items()} for row in reader]
        return rows, headers


def load_applicants(path: str | Path) -> list[ApplicantRecord]:
    rows, headers = _read_table(path)
    name_col = _pick_optional(headers, APPLICANT_NAME_CANDIDATES)
    first_col = _pick_optional(headers, APPLICANT_FIRST_CANDIDATES)
    last_col = _pick_optional(headers, APPLICANT_LAST_CANDIDATES)
    institute_col = _pick_optional(headers, APPLICANT_INSTITUTE_CANDIDATES)
    study_col = _pick_optional(headers, APPLICANT_STUDY_CANDIDATES)
    title_col = _pick_optional(headers, APPLICANT_TITLE_CANDIDATES)
    applicants: list[ApplicantRecord] = []
    for row in rows:
        if name_col:
            first, last = _split_name(row.get(name_col, ''))
        else:
            first = row.get(first_col or '', '').strip()
            last = row.get(last_col or '', '').strip()
        if not (first or last):
            continue
        applicants.append(ApplicantRecord(
            first_name=first,
            last_name=last,
            institute=row.get(institute_col or '', '').strip(),
            study=row.get(study_col or '', '').strip(),
            title=row.get(title_col or '', '').strip(),
        ))
    return applicants


def load_jurors(path: str | Path) -> list[JurorRecord]:
    rows, headers = _read_table(path)
    name_col = _pick_optional(headers, JUROR_NAME_CANDIDATES)
    first_col = _pick_optional(headers, JUROR_FIRST_CANDIDATES)
    last_col = _pick_optional(headers, JUROR_LAST_CANDIDATES)
    institute_col = _pick_optional(headers, JUROR_INSTITUTE_CANDIDATES)
    expertise_col = _pick_optional(headers, JUROR_EXPERTISE_CANDIDATES)
    jurors: list[JurorRecord] = []
    for row in rows:
        if name_col:
            first, last = _split_name(row.get(name_col, ''))
        else:
            first = row.get(first_col or '', '').strip()
            last = row.get(last_col or '', '').strip()
        if not (first or last):
            continue
        jurors.append(JurorRecord(
            first_name=first,
            last_name=last,
            institute=row.get(institute_col or '', '').strip(),
            expertise=row.get(expertise_col or '', '').strip(),
        ))
    return jurors


def write_allocation_plan(path: str | Path, plan: AllocationPlan) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Assignments'
    ws.append(['Bewerber', 'Juror', 'Expertise Score', 'Befangenheit'])
    for item in plan.assignments:
        ws.append([item.applicant_name, item.juror_name, item.expertise_score, item.conflict])

    ws2 = wb.create_sheet('Juror loads')
    ws2.append(['Juror', 'Load'])
    for juror, load in plan.juror_loads.items():
        ws2.append([juror, load])

    ws3 = wb.create_sheet('Summary')
    ws3.append(['Selected jurors'])
    for name in plan.selected_jurors:
        ws3.append([name])
    ws3.append([])
    ws3.append(['Unassigned applicants'])
    for name in plan.unassigned_applicants:
        ws3.append([name])
    ws3.append([])
    ws3.append(['Notes'])
    for note in plan.notes:
        ws3.append([note])

    wb.save(path)
