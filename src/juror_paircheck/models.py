from dataclasses import dataclass, field


@dataclass
class PairRow:
    applicant_first: str
    applicant_last: str
    juror_first: str
    juror_last: str
    raw: dict[str, str] = field(default_factory=dict)


@dataclass
class SearchHit:
    title: str
    url: str
    authors_text: str
    kind: str = ''


@dataclass
class ResearcherProfile:
    full_name: str
    url: str
    affiliation: str = ''
    affiliation_url: str = ''


@dataclass
class CheckResult:
    conflict: str
    reason: str
    evidence: str
    hits: list[SearchHit] = field(default_factory=list)


@dataclass
class ApplicantRecord:
    first_name: str
    last_name: str
    institute: str = ''
    study: str = ''
    title: str = ''

    @property
    def full_name(self) -> str:
        return ' '.join(x for x in [self.first_name, self.last_name] if x).strip()


@dataclass
class JurorRecord:
    first_name: str
    last_name: str
    institute: str = ''
    expertise: str = ''

    @property
    def full_name(self) -> str:
        return ' '.join(x for x in [self.first_name, self.last_name] if x).strip()


@dataclass
class AllocationAssignment:
    applicant_name: str
    juror_name: str
    expertise_score: float
    conflict: str = 'Nicht geprüft'


@dataclass
class AllocationPlan:
    assignments: list[AllocationAssignment] = field(default_factory=list)
    selected_jurors: list[str] = field(default_factory=list)
    juror_loads: dict[str, int] = field(default_factory=dict)
    unassigned_applicants: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
