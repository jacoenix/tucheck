from juror_paircheck.allocation import allocate_reviewers
from juror_paircheck.models import ApplicantRecord, CheckResult, JurorRecord


def _fake_checker(conflicts: set[tuple[str, str]]):
    def checker(pair):
        applicant = f'{pair.applicant_first} {pair.applicant_last}'.strip()
        juror = f'{pair.juror_first} {pair.juror_last}'.strip()
        return CheckResult(
            conflict='Ja' if (applicant, juror) in conflicts else 'Nein',
            reason='',
            evidence='',
            hits=[],
        )

    return checker


def test_allocate_reviewers_balances_loads_and_selects_reasonable_jurors():
    applicants = [
        ApplicantRecord('A1', 'One', institute='I1', study='CS', title='machine learning medical imaging'),
        ApplicantRecord('A2', 'Two', institute='I1', study='CS', title='deep learning radiology'),
        ApplicantRecord('A3', 'Three', institute='I1', study='CS', title='computer vision diagnostics'),
        ApplicantRecord('A4', 'Four', institute='I2', study='ET', title='power systems optimization'),
        ApplicantRecord('A5', 'Five', institute='I2', study='ET', title='energy grid control'),
    ]
    jurors = [
        JurorRecord('Julia', 'ML', institute='X1', expertise='machine learning medical imaging radiology diagnostics'),
        JurorRecord('Franz', 'Energy', institute='X2', expertise='power systems energy optimization grid control'),
        JurorRecord('Theo', 'History', institute='X3', expertise='ancient history literature philosophy'),
    ]

    plan = allocate_reviewers(applicants, jurors, 2, conflict_checker=_fake_checker(set()))

    assert len(plan.selected_jurors) == 2
    assert len(plan.assignments) == 5
    loads = sorted(plan.juror_loads.values())
    assert loads == [2, 3]
    assert 'Theo History' not in plan.selected_jurors
    assert all(item.conflict == 'Nein' for item in plan.assignments)


def test_allocate_reviewers_repairs_conflicts_within_fixed_selected_pool_only():
    applicants = [
        ApplicantRecord('Alice', 'One', title='alpha systems'),
        ApplicantRecord('Bob', 'Two', title='beta systems'),
    ]
    jurors = [
        JurorRecord('Julia', 'Primary', expertise='alpha beta systems'),
        JurorRecord('Frank', 'Primary', expertise='alpha beta systems'),
        JurorRecord('Nina', 'Reserve', expertise='beta systems'),
    ]

    conflicts = {
        ('Alice One', 'Julia Primary'),
        ('Bob Two', 'Frank Primary'),
    }

    plan = allocate_reviewers(applicants, jurors, 2, conflict_checker=_fake_checker(conflicts))

    assert set(plan.selected_jurors) == {'Julia Primary', 'Frank Primary'}
    assigned = {item.applicant_name: item.juror_name for item in plan.assignments}
    assert assigned == {
        'Alice One': 'Frank Primary',
        'Bob Two': 'Julia Primary',
    }
    assert all(item.conflict == 'Nein' for item in plan.assignments)
    assert 'Nina Reserve' not in assigned.values()
    assert any('Reservejuroren außerhalb des Pools werden nicht verwendet' in note for note in plan.notes)


def test_allocate_reviewers_keeps_requested_active_pool_fixed_and_leaves_unassignable_rows_unassigned():
    applicants = [
        ApplicantRecord('Alice', 'One', title='alpha systems'),
        ApplicantRecord('Bob', 'Two', title='beta systems'),
    ]
    jurors = [
        JurorRecord('Julia', 'Primary', expertise='alpha systems beta systems advanced optimization'),
        JurorRecord('Frank', 'Reserve', expertise='miscellaneous history literature'),
    ]

    conflicts = {
        ('Alice One', 'Julia Primary'),
    }

    plan = allocate_reviewers(applicants, jurors, 1, conflict_checker=_fake_checker(conflicts))

    assert plan.selected_jurors == ['Julia Primary']
    assigned = {item.applicant_name: item.juror_name for item in plan.assignments}
    assert assigned == {
        'Bob Two': 'Julia Primary',
    }
    assert plan.unassigned_applicants == ['Alice One']
    assert 'Frank Reserve' not in assigned.values()
    assert any('nicht konfliktfrei zugeteilt' in note for note in plan.notes)


def test_allocate_reviewers_systematically_retries_alternatives_inside_fixed_pool():
    applicants = [
        ApplicantRecord('Alice', 'One', title='topic alpha'),
        ApplicantRecord('Bob', 'Two', title='topic beta'),
        ApplicantRecord('Cara', 'Three', title='topic gamma'),
    ]
    jurors = [
        JurorRecord('J1', 'Pool', expertise='topic alpha topic beta topic gamma'),
        JurorRecord('J2', 'Pool', expertise='topic alpha topic beta topic gamma'),
        JurorRecord('J3', 'Pool', expertise='topic alpha topic beta topic gamma'),
    ]

    conflicts = {
        ('Alice One', 'J1 Pool'),
        ('Alice One', 'J2 Pool'),
        ('Bob Two', 'J2 Pool'),
        ('Cara Three', 'J3 Pool'),
    }

    plan = allocate_reviewers(applicants, jurors, 3, conflict_checker=_fake_checker(conflicts))

    assigned = {item.applicant_name: item.juror_name for item in plan.assignments}
    assert assigned == {
        'Alice One': 'J3 Pool',
        'Bob Two': 'J1 Pool',
        'Cara Three': 'J2 Pool',
    }
    assert all(item.conflict == 'Nein' for item in plan.assignments)
    assert any('erneute Optimierung' in note for note in plan.notes)


def test_allocate_reviewers_uses_bounded_conflict_checks_when_early_window_is_enough():
    applicants = [
        ApplicantRecord('Alice', 'One', title='topic alpha'),
        ApplicantRecord('Bob', 'Two', title='topic beta'),
        ApplicantRecord('Cara', 'Three', title='topic gamma'),
    ]
    jurors = [
        JurorRecord('J1', 'Pool', expertise='topic alpha'),
        JurorRecord('J2', 'Pool', expertise='topic beta'),
        JurorRecord('J3', 'Pool', expertise='topic gamma'),
        JurorRecord('J4', 'Pool', expertise='topic delta'),
    ]

    call_count = 0

    def checker(pair):
        nonlocal call_count
        call_count += 1
        return CheckResult(conflict='Nein', reason='', evidence='', hits=[])

    plan = allocate_reviewers(applicants, jurors, 4, conflict_checker=checker)

    assert len(plan.assignments) == 3
    assert call_count < 12
    assert any('begrenzter Kandidatenscan' in note for note in plan.notes)
    assert any('Konfliktchecks ausgeführt' in note for note in plan.notes)


def test_allocate_reviewers_returns_empty_plan_for_no_applicants():
    jurors = [JurorRecord('Julia', 'Primary', expertise='machine learning')]

    plan = allocate_reviewers([], jurors, 1, conflict_checker=_fake_checker(set()))

    assert plan.assignments == []
    assert plan.selected_jurors == []
    assert plan.notes == ['Keine Bewerber geladen.']
