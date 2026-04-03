from __future__ import annotations

import os
import secrets
import tempfile
from functools import wraps
from pathlib import Path

from flask import Flask, Response, render_template, request, send_file

from .allocation import allocate_reviewers
from .allocation_io import load_applicants, load_jurors, write_allocation_plan
from .checker import check_pair
from .csvio import read_pairs, write_pairs
from .models import PairRow
from .processor import enrich_rows

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / 'templates'

SAMPLE_CSV = '''Vorname Bewerberin;Nachname Bewerbein;Vorname Juror;Nachname Juror
Alexander;Pechhacker;Georg;Schitter
Dominik;Skrna;Franz;Winter
'''


def _split_full_name(name: str) -> tuple[str, str]:
    parts = [p for p in (name or '').strip().replace(',', ' ').split() if p]
    if not parts:
        return '', ''
    if len(parts) == 1:
        return parts[0], ''
    return parts[0], ' '.join(parts[1:])


def _save_upload(upload, prefix: str, default_suffix: str) -> str:
    suffix = Path(upload.filename or '').suffix.lower() or default_suffix
    temp_file = tempfile.NamedTemporaryFile(prefix=prefix, suffix=suffix, delete=False)
    temp_file.close()
    upload.save(temp_file.name)
    return temp_file.name


def _check_basic_auth(auth_header: str | None, username: str, password: str) -> bool:
    if not auth_header or not auth_header.startswith('Basic '):
        return False
    import base64
    try:
        decoded = base64.b64decode(auth_header.split(' ', 1)[1]).decode('utf-8')
        provided_user, provided_pass = decoded.split(':', 1)
    except Exception:
        return False
    return secrets.compare_digest(provided_user, username) and secrets.compare_digest(provided_pass, password)


def create_app() -> Flask:
    app = Flask(__name__, template_folder=str(TEMPLATES_DIR))

    basic_auth_user = os.getenv('BASIC_AUTH_USER', '').strip()
    basic_auth_password = os.getenv('BASIC_AUTH_PASSWORD', '').strip()

    def require_basic_auth(view_func):
        @wraps(view_func)
        def wrapper(*args, **kwargs):
            if not basic_auth_user or not basic_auth_password:
                return view_func(*args, **kwargs)
            if _check_basic_auth(request.headers.get('Authorization'), basic_auth_user, basic_auth_password):
                return view_func(*args, **kwargs)
            return Response(
                'Authentication required.',
                401,
                {'WWW-Authenticate': 'Basic realm="TUcheck"'},
            )
        return wrapper

    @app.get('/')
    @require_basic_auth
    def index():
        return render_template('index.html', sample_csv=SAMPLE_CSV, batch_result=None, single_result=None, allocation_result=None, errors=[], applicant_name='', juror_name='')

    @app.post('/check-file')
    @require_basic_auth
    def check_file():
        upload = request.files.get('file')
        errors: list[str] = []
        batch_result = None
        single_result = None

        if upload and upload.filename:
            input_path = Path(_save_upload(upload, 'paircheck-in-', '.csv'))
            original_name = Path(upload.filename).name
        else:
            errors.append('Bitte eine Datei hochladen.')
            return render_template('index.html', sample_csv=SAMPLE_CSV, batch_result=None, single_result=None, allocation_result=None, errors=errors, applicant_name='', juror_name='')

        try:
            rows, pairs, headers = read_pairs(input_path)
            enriched = enrich_rows(rows, pairs)
            out_suffix = Path(original_name).suffix.lower() or '.csv'
            out_file = tempfile.NamedTemporaryFile(prefix='paircheck-out-', suffix=out_suffix, delete=False)
            out_file.close()
            output_path = Path(out_file.name)
            write_pairs(output_path, headers, enriched)
            yes_count = sum(1 for row in enriched if (row.get('Befangenheit') or '').strip().lower() == 'ja')
            batch_result = {
                'filename': f"{Path(original_name).stem}.checked{out_suffix}",
                'download_path': str(output_path),
                'rows': len(enriched),
                'yes_count': yes_count,
                'hits_column': 'Treffer',
            }
        except Exception as exc:  # noqa: BLE001
            errors.append(f'Fehler beim Verarbeiten: {exc}')

        return render_template('index.html', sample_csv=SAMPLE_CSV, batch_result=batch_result, single_result=single_result, allocation_result=None, errors=errors, applicant_name='', juror_name='')

    @app.get('/download')
    @require_basic_auth
    def download():
        path = request.args.get('path')
        filename = request.args.get('filename') or 'checked-output.csv'
        if not path:
            return Response('Missing file.', status=400)
        return send_file(path, as_attachment=True, download_name=filename)

    @app.post('/single-check')
    @require_basic_auth
    def single_check():
        applicant_name = (request.form.get('applicant_name') or '').strip()
        juror_name = (request.form.get('juror_name') or '').strip()
        applicant_first, applicant_last = _split_full_name(applicant_name)
        juror_first, juror_last = _split_full_name(juror_name)
        errors: list[str] = []
        batch_result = None
        single_result = None
        if not (applicant_first and applicant_last and juror_first and juror_last):
            errors.append('Bitte pro Person den vollständigen Namen eingeben.')
        else:
            pair = PairRow(applicant_first, applicant_last, juror_first, juror_last)
            result = check_pair(pair)
            single_result = {
                'applicant': f'{applicant_first} {applicant_last}',
                'juror': f'{juror_first} {juror_last}',
                'conflict': result.conflict,
                'reason': result.reason,
                'evidence': result.evidence,
                'hits': result.hits,
            }
        return render_template('index.html', sample_csv=SAMPLE_CSV, batch_result=batch_result, single_result=single_result, allocation_result=None, errors=errors, applicant_name=applicant_name, juror_name=juror_name)

    @app.post('/allocate')
    @require_basic_auth
    def allocate():
        applicant_file = request.files.get('applicant_file')
        juror_file = request.files.get('juror_file')
        juror_count_raw = (request.form.get('juror_count') or '').strip()
        errors: list[str] = []

        if not applicant_file or not applicant_file.filename:
            errors.append('Bitte eine Bewerberliste hochladen.')
        if not juror_file or not juror_file.filename:
            errors.append('Bitte eine Jurorenliste hochladen.')
        try:
            juror_count = int(juror_count_raw)
            if juror_count <= 0:
                raise ValueError
        except Exception:
            errors.append('Bitte eine gültige Anzahl Juroren für diese Runde eingeben.')
            juror_count = 0

        if errors:
            return render_template('index.html', sample_csv=SAMPLE_CSV, batch_result=None, single_result=None, allocation_result=None, errors=errors, applicant_name='', juror_name='')

        applicant_path = _save_upload(applicant_file, 'alloc-app-', '.xlsx')
        juror_path = _save_upload(juror_file, 'alloc-jur-', '.xlsx')

        allocation_result = None
        try:
            applicants = load_applicants(applicant_path)
            jurors = load_jurors(juror_path)
            plan = allocate_reviewers(applicants, jurors, juror_count)
            out_file = tempfile.NamedTemporaryFile(prefix='allocation-out-', suffix='.xlsx', delete=False)
            out_file.close()
            write_allocation_plan(out_file.name, plan)
            assignment_count = len(plan.assignments)
            unassigned_count = len(plan.unassigned_applicants)
            allocation_result = {
                'filename': 'juror-allocation.xlsx',
                'download_path': out_file.name,
                'applicant_count': len(applicants),
                'juror_pool_count': len(jurors),
                'active_juror_count': juror_count,
                'assignment_count': assignment_count,
                'unassigned_count': unassigned_count,
                'selected_jurors': plan.selected_jurors,
                'notes': plan.notes,
                'coverage_pct': 0 if not applicants else round((assignment_count / len(applicants)) * 100),
                'status': 'vollständig' if applicants and unassigned_count == 0 else 'teilweise' if assignment_count else 'leer',
            }
        except Exception as exc:  # noqa: BLE001
            errors.append(f'Fehler bei der Zuteilung: {exc}')

        return render_template('index.html', sample_csv=SAMPLE_CSV, batch_result=None, single_result=None, allocation_result=allocation_result, errors=errors, applicant_name='', juror_name='')

    return app


def main() -> None:
    app = create_app()
    port = int(os.getenv('PORT', '5050'))
    app.run(host='0.0.0.0', port=port, debug=False)


if __name__ == '__main__':
    main()
