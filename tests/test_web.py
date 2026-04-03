import io

from openpyxl import Workbook, load_workbook

from juror_paircheck import web
from juror_paircheck.models import AllocationAssignment, AllocationPlan, CheckResult, SearchHit
from juror_paircheck.web import create_app


def test_index_loads():
    app = create_app()
    client = app.test_client()
    response = client.get('/')
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert 'TUcheck' in text
    assert 'Forschungsförderung' in text
    assert 'Vorgang läuft gerade' in text
    assert 'Zuteilung erstellen' in text


def test_single_check_form_works_for_known_positive(monkeypatch):
    app = create_app()
    client = app.test_client()

    def fake_check_pair(_pair):
        return CheckResult(
            conflict='Ja',
            reason='Treffer gefunden.',
            evidence='https://example.test/hit',
            hits=[SearchHit(title='Paper', url='https://example.test/hit', authors_text='Alexander Pechhacker; Georg Schitter')],
        )

    monkeypatch.setattr(web, 'check_pair', fake_check_pair)
    response = client.post('/single-check', data={
        'applicant_name': 'Alexander Pechhacker',
        'juror_name': 'Georg Schitter',
    })
    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Einzelergebnis' in text
    assert 'Ja' in text


def test_batch_csv_upload_returns_download_link(monkeypatch):
    app = create_app()
    client = app.test_client()

    def fake_check_pair(_pair):
        return CheckResult(conflict='Ja', reason='', evidence='https://example.test/hit', hits=[SearchHit(title='Hit', url='https://example.test/hit', authors_text='x')])

    monkeypatch.setattr(web, 'check_pair', fake_check_pair)
    monkeypatch.setattr('juror_paircheck.processor.check_pair', fake_check_pair)

    content = ('Vorname Bewerberin;Nachname Bewerbein;Vorname Juror;Nachname Juror\n'
               'Alexander;Pechhacker;Georg;Schitter\n')
    response = client.post('/check-file', data={
        'file': (io.BytesIO(content.encode('utf-8')), 'pairs.csv')
    }, content_type='multipart/form-data')
    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Geprüfte Datei herunterladen' in text


def test_batch_xlsx_upload_returns_download_link(monkeypatch):
    app = create_app()
    client = app.test_client()

    def fake_check_pair(_pair):
        return CheckResult(conflict='Ja', reason='', evidence='https://example.test/hit', hits=[SearchHit(title='Hit', url='https://example.test/hit', authors_text='x')])

    monkeypatch.setattr(web, 'check_pair', fake_check_pair)
    monkeypatch.setattr('juror_paircheck.processor.check_pair', fake_check_pair)

    wb = Workbook()
    ws = wb.active
    ws.append(['Vorname Bewerberin', 'Nachname Bewerbein', 'Vorname Juror', 'Nachname Juror'])
    ws.append(['Alexander', 'Pechhacker', 'Georg', 'Schitter'])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    response = client.post('/check-file', data={
        'file': (buffer, 'pairs.xlsx')
    }, content_type='multipart/form-data')
    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Geprüfte Datei herunterladen' in text


def test_allocate_returns_direct_result_and_serves_result_download(monkeypatch):
    app = create_app()
    client = app.test_client()

    def fake_allocate_reviewers(applicants, jurors, juror_count):
        assert len(applicants) == 1
        assert len(jurors) == 1
        assert juror_count == 1
        return AllocationPlan(
            assignments=[
                AllocationAssignment(
                    applicant_name='Alice Applicant',
                    juror_name='Julia Juror',
                    expertise_score=0.91,
                    conflict='Nein',
                )
            ],
            selected_jurors=['Julia Juror'],
            juror_loads={'Julia Juror': 1},
            unassigned_applicants=[],
            notes=[
                'Abschnitt 3 nutzt einen festen aktiven Jurorenpool basierend auf der angeforderten Jurorenzahl.',
                'Befangenheitsprüfung und Reparatur laufen nur innerhalb dieses gewählten Pools; Reservejuroren außerhalb des Pools werden nicht verwendet.',
            ],
        )

    monkeypatch.setattr(web, 'allocate_reviewers', fake_allocate_reviewers)

    applicant_wb = Workbook()
    applicant_ws = applicant_wb.active
    applicant_ws.append(['Vorname', 'Nachname', 'Institut', 'Studium', 'Titel'])
    applicant_ws.append(['Alice', 'Applicant', 'Inst A', 'AI', 'machine learning'])
    applicant_buffer = io.BytesIO()
    applicant_wb.save(applicant_buffer)
    applicant_buffer.seek(0)

    juror_wb = Workbook()
    juror_ws = juror_wb.active
    juror_ws.append(['Vorname', 'Nachname', 'Institut', 'Expertise'])
    juror_ws.append(['Julia', 'Juror', 'Inst B', 'machine learning'])
    juror_buffer = io.BytesIO()
    juror_wb.save(juror_buffer)
    juror_buffer.seek(0)

    response = client.post('/allocate', data={
        'applicant_file': (applicant_buffer, 'applicants.xlsx'),
        'juror_file': (juror_buffer, 'jurors.xlsx'),
        'juror_count': '1',
    }, content_type='multipart/form-data')
    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Zuteilungsergebnis' in text
    assert 'Abdeckung' in text
    assert 'Zuteilung herunterladen' in text

    download_path = text.split('/download?path=', 1)[1].split('&filename=', 1)[0]
    download_response = client.get(f'/download?path={download_path}&filename=juror-allocation.xlsx')
    assert download_response.status_code == 200
    downloaded = load_workbook(io.BytesIO(download_response.data))
    assert 'Assignments' in downloaded.sheetnames
    rows = list(downloaded['Assignments'].iter_rows(values_only=True))
    assert rows[1][0] == 'Alice Applicant'
    assert rows[1][1] == 'Julia Juror'
    assert rows[1][3] == 'Nein'
