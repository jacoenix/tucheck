from __future__ import annotations

import heapq
import unicodedata
from difflib import SequenceMatcher

from .checker import check_pair
from .models import AllocationAssignment, AllocationPlan, ApplicantRecord, JurorRecord, PairRow


def _norm(text: str) -> str:
    text = unicodedata.normalize('NFKD', text or '')
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower()


STOPWORDS = {
    'and', 'the', 'for', 'with', 'von', 'und', 'der', 'die', 'das', 'des', 'den', 'dem', 'zur', 'zum',
    'fuer', 'für', 'techn', 'technischen', 'wissenschaften', 'doktoratsstudium', 'dr', 'studium', 'of',
    'area', 'research', 'gruppe', 'forschungsgruppe', 'forschungsbereich', 'institut', 'institute',
    'fakultat', 'fakultät', 'dissertationsgebiet', 'wissenschaften', 'theory', 'practice', 'advanced',
    'systems', 'systeme', 'methods', 'methoden', 'modelling', 'modeling', 'data', 'science'
}


def _tokens(text: str) -> set[str]:
    raw = ''.join(ch if ch.isalnum() else ' ' for ch in _norm(text))
    return {tok for tok in raw.split() if len(tok) > 2 and tok not in STOPWORDS}


def _applicant_blob(applicant: ApplicantRecord) -> str:
    return ' | '.join(x for x in [applicant.institute, applicant.study, applicant.title] if x)


def _juror_blob(juror: JurorRecord) -> str:
    return ' | '.join(x for x in [juror.institute, juror.expertise] if x)


def _weighted_overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return (2 * len(a & b)) / (len(a) + len(b))


def _rare_token_bonus(applicant_tokens: set[str], juror_tokens: set[str]) -> float:
    overlap = applicant_tokens & juror_tokens
    if not overlap:
        return 0.0
    score = 0.0
    for tok in overlap:
        if len(tok) >= 10:
            score += 0.05
        elif len(tok) >= 7:
            score += 0.03
        else:
            score += 0.015
    return min(score, 0.2)


def expertise_score(applicant: ApplicantRecord, juror: JurorRecord) -> float:
    title_tokens = _tokens(applicant.title)
    study_tokens = _tokens(applicant.study)
    institute_tokens = _tokens(applicant.institute)
    applicant_all = title_tokens | study_tokens | institute_tokens

    expertise_tokens = _tokens(juror.expertise)
    juror_inst_tokens = _tokens(juror.institute)
    juror_all = expertise_tokens | juror_inst_tokens

    title_match = _weighted_overlap(title_tokens, juror_all)
    study_match = _weighted_overlap(study_tokens, juror_all)
    institute_match = _weighted_overlap(institute_tokens, juror_all)
    overall_match = _weighted_overlap(applicant_all, juror_all)
    rare_bonus = _rare_token_bonus(applicant_all, juror_all)
    seq = SequenceMatcher(None, _norm(_applicant_blob(applicant)), _norm(_juror_blob(juror))).ratio()

    score = 0.35 * title_match + 0.1 * study_match + 0.1 * institute_match + 0.25 * overall_match + 0.1 * seq + rare_bonus
    if applicant.institute and juror.institute and _norm(applicant.institute) == _norm(juror.institute):
        score += 0.03
    return round(min(score, 1.0), 4)


def _capacities(total_applicants: int, juror_count: int) -> list[int]:
    base = total_applicants // juror_count
    extra = total_applicants % juror_count
    return [base + 1] * extra + [base] * (juror_count - extra)


class _Edge:
    def __init__(self, to: int, rev: int, cap: int, cost: int) -> None:
        self.to = to
        self.rev = rev
        self.cap = cap
        self.cost = cost


def _add_edge(graph: list[list[_Edge]], fr: int, to: int, cap: int, cost: int) -> None:
    graph[fr].append(_Edge(to, len(graph[to]), cap, cost))
    graph[to].append(_Edge(fr, len(graph[fr]) - 1, 0, -cost))


def _min_cost_flow(graph: list[list[_Edge]], s: int, t: int, maxf: int) -> tuple[int, int]:
    n = len(graph)
    flow = 0
    cost = 0
    potential = [0] * n

    while flow < maxf:
        dist = [10**18] * n
        prev_v = [-1] * n
        prev_e = [-1] * n
        dist[s] = 0
        pq: list[tuple[int, int]] = [(0, s)]

        while pq:
            cur_dist, v = heapq.heappop(pq)
            if cur_dist != dist[v]:
                continue
            for i, e in enumerate(graph[v]):
                if e.cap <= 0:
                    continue
                nd = cur_dist + e.cost + potential[v] - potential[e.to]
                if nd < dist[e.to]:
                    dist[e.to] = nd
                    prev_v[e.to] = v
                    prev_e[e.to] = i
                    heapq.heappush(pq, (nd, e.to))

        if dist[t] == 10**18:
            break

        for v in range(n):
            if dist[v] < 10**18:
                potential[v] += dist[v]

        addf = maxf - flow
        v = t
        while v != s:
            e = graph[prev_v[v]][prev_e[v]]
            addf = min(addf, e.cap)
            v = prev_v[v]

        v = t
        while v != s:
            e = graph[prev_v[v]][prev_e[v]]
            e.cap -= addf
            graph[v][e.rev].cap += addf
            v = prev_v[v]

        flow += addf
        cost += potential[t] * addf

    return flow, cost


def _choose_jurors(
    applicants: list[ApplicantRecord],
    jurors: list[JurorRecord],
    juror_count: int,
    score_matrix: list[list[float]],
) -> list[int]:
    juror_scores: list[tuple[float, int, int]] = []
    for j_idx, _juror in enumerate(jurors):
        applicant_scores = [score_matrix[a_idx][j_idx] for a_idx in range(len(applicants))]
        top_scores = sorted(applicant_scores, reverse=True)[: max(1, min(len(applicants), 6))]
        juror_scores.append((sum(top_scores), sum(1 for s in top_scores if s > 0.05), j_idx))
    juror_scores.sort(reverse=True)
    return [j_idx for _, _, j_idx in juror_scores[:juror_count]]


def _run_assignment(
    applicant_indices: list[int],
    selected_idx: list[int],
    slot_capacities: list[int],
    score_matrix: list[list[float]],
    allowed_edges: set[tuple[int, int]] | None = None,
) -> dict[int, int]:
    if not applicant_indices:
        return {}

    n_app = len(applicant_indices)
    n_jur = len(selected_idx)
    node_count = 2 + n_app + n_jur
    src = 0
    app_offset = 1
    jur_offset = 1 + n_app
    sink = node_count - 1
    graph: list[list[_Edge]] = [[] for _ in range(node_count)]

    for local_ai in range(n_app):
        _add_edge(graph, src, app_offset + local_ai, 1, 0)

    edge_refs: dict[tuple[int, int], tuple[int, int]] = {}
    for local_ai, ai in enumerate(applicant_indices):
        for sj, j_idx in enumerate(selected_idx):
            if allowed_edges is not None and (ai, j_idx) not in allowed_edges:
                continue
            score = score_matrix[ai][j_idx]
            cost = -int(round(score * 10000))
            edge_refs[(local_ai, sj)] = (app_offset + local_ai, len(graph[app_offset + local_ai]))
            _add_edge(graph, app_offset + local_ai, jur_offset + sj, 1, cost)

    for sj, cap in enumerate(slot_capacities):
        if cap > 0:
            _add_edge(graph, jur_offset + sj, sink, cap, 0)

    _min_cost_flow(graph, src, sink, n_app)

    assignments: dict[int, int] = {}
    for (local_ai, sj), (node, edge_idx) in edge_refs.items():
        edge = graph[node][edge_idx]
        if edge.cap == 0:
            assignments[applicant_indices[local_ai]] = sj
    return assignments


def _pair_conflict_cache_key(applicant: ApplicantRecord, juror: JurorRecord) -> tuple[str, str, str, str]:
    return (applicant.first_name, applicant.last_name, juror.first_name, juror.last_name)


def _conflict_cache_get(
    applicant: ApplicantRecord,
    juror: JurorRecord,
    conflict_checker,
    cache: dict[tuple[str, str, str, str], str],
    stats: dict[str, int],
) -> str:
    key = _pair_conflict_cache_key(applicant, juror)
    if key in cache:
        stats['cache_hits'] += 1
        return cache[key]

    pair = PairRow(
        applicant_first=applicant.first_name,
        applicant_last=applicant.last_name,
        juror_first=juror.first_name,
        juror_last=juror.last_name,
    )
    result = conflict_checker(pair).conflict
    cache[key] = result
    stats['checks_run'] += 1
    return result


def _ranked_edges(score_matrix: list[list[float]], selected_idx: list[int]) -> dict[int, list[int]]:
    ranked: dict[int, list[int]] = {}
    for ai in range(len(score_matrix)):
        ranked[ai] = sorted(selected_idx, key=lambda j_idx: score_matrix[ai][j_idx], reverse=True)
    return ranked


def _candidate_limit(selected_count: int, attempt: int) -> int:
    if selected_count <= 2:
        return selected_count
    return min(selected_count, max(2, attempt * 2))


def _build_allowed_edges(
    applicants: list[ApplicantRecord],
    jurors: list[JurorRecord],
    selected_idx: list[int],
    ranked_edges: dict[int, list[int]],
    conflict_checker,
    conflict_cache: dict[tuple[str, str, str, str], str],
    stats: dict[str, int],
    attempt: int,
) -> set[tuple[int, int]]:
    allowed_edges: set[tuple[int, int]] = set()
    limit = _candidate_limit(len(selected_idx), attempt)
    stats['max_candidates_per_applicant'] = max(stats['max_candidates_per_applicant'], limit)

    for ai, applicant in enumerate(applicants):
        for j_idx in ranked_edges[ai][:limit]:
            if _conflict_cache_get(applicant, jurors[j_idx], conflict_checker, conflict_cache, stats).strip().lower() != 'ja':
                allowed_edges.add((ai, j_idx))

    return allowed_edges


def allocate_reviewers(
    applicants: list[ApplicantRecord],
    jurors: list[JurorRecord],
    juror_count: int,
    conflict_checker=check_pair,
) -> AllocationPlan:
    if juror_count <= 0:
        raise ValueError('Juror count must be positive.')
    if juror_count > len(jurors):
        raise ValueError('Juror count exceeds number of available jurors.')
    if not applicants:
        return AllocationPlan(notes=['Keine Bewerber geladen.'])

    score_matrix = [
        [expertise_score(applicant, juror) for juror in jurors]
        for applicant in applicants
    ]

    selected_idx = _choose_jurors(applicants, jurors, juror_count, score_matrix)
    selected_jurors = [jurors[i] for i in selected_idx]
    capacities = _capacities(len(applicants), juror_count)
    ranked_edges = _ranked_edges(score_matrix, selected_idx)

    initial_assignments = _run_assignment(list(range(len(applicants))), selected_idx, capacities, score_matrix)

    conflict_cache: dict[tuple[str, str, str, str], str] = {}
    stats = {
        'checks_run': 0,
        'cache_hits': 0,
        'attempts': 0,
        'max_candidates_per_applicant': 0,
    }

    repaired_assignments: dict[int, int] = {}
    used_full_scan = False
    for attempt in range(1, len(selected_idx) + 1):
        stats['attempts'] = attempt
        allowed_edges = _build_allowed_edges(
            applicants,
            jurors,
            selected_idx,
            ranked_edges,
            conflict_checker,
            conflict_cache,
            stats,
            attempt,
        )
        repaired_assignments = _run_assignment(
            list(range(len(applicants))),
            selected_idx,
            capacities,
            score_matrix,
            allowed_edges=allowed_edges,
        )
        if len(repaired_assignments) == len(applicants):
            break
        if len(allowed_edges) == len(applicants) * len(selected_idx):
            used_full_scan = True
            break
    else:
        used_full_scan = True

    conflict_matrix: dict[tuple[int, int], str] = {}
    needed_edges = {(ai, selected_idx[sj]) for ai, sj in initial_assignments.items()}
    needed_edges.update((ai, selected_idx[sj]) for ai, sj in repaired_assignments.items())
    for ai, j_idx in needed_edges:
        conflict_matrix[(ai, j_idx)] = _conflict_cache_get(applicants[ai], jurors[j_idx], conflict_checker, conflict_cache, stats)

    assignments: list[AllocationAssignment] = []
    juror_loads: dict[str, int] = {j.full_name: 0 for j in selected_jurors}
    total_score = 0.0

    for ai, sj in sorted(repaired_assignments.items()):
        applicant = applicants[ai]
        juror = selected_jurors[sj]
        actual_juror_idx = selected_idx[sj]
        score = score_matrix[ai][actual_juror_idx]
        assignments.append(
            AllocationAssignment(
                applicant_name=applicant.full_name,
                juror_name=juror.full_name,
                expertise_score=score,
                conflict=conflict_matrix[(ai, actual_juror_idx)],
            )
        )
        juror_loads[juror.full_name] += 1
        total_score += score

    unassigned = [app.full_name for idx, app in enumerate(applicants) if idx not in repaired_assignments]
    initial_conflicts = sum(
        1
        for ai, sj in initial_assignments.items()
        if conflict_matrix[(ai, selected_idx[sj])].strip().lower() == 'ja'
    )
    repaired_count = sum(
        1
        for ai, sj in initial_assignments.items()
        if repaired_assignments.get(ai) != sj and conflict_matrix[(ai, selected_idx[sj])].strip().lower() == 'ja'
    )

    impossible_due_to_conflicts = 0
    for ai, applicant in enumerate(applicants):
        if ai in repaired_assignments:
            continue
        statuses = [
            _conflict_cache_get(applicant, jurors[j_idx], conflict_checker, conflict_cache, stats).strip().lower()
            for j_idx in selected_idx
        ]
        if statuses and all(status == 'ja' for status in statuses):
            impossible_due_to_conflicts += 1
            for j_idx, status in zip(selected_idx, statuses, strict=True):
                conflict_matrix[(ai, j_idx)] = 'Ja' if status == 'ja' else 'Nein'

    notes = [
        'Abschnitt 3 nutzt einen festen aktiven Jurorenpool basierend auf der angeforderten Jurorenzahl.',
        'Befangenheitsprüfung und Reparatur laufen nur innerhalb dieses gewählten Pools; Reservejuroren außerhalb des Pools werden nicht verwendet.',
        'Konfliktprüfung wird jetzt stufenweise und gecacht aufgebaut: zuerst nur starke Kandidaten, nur bei Bedarf breiter innerhalb desselben festen Pools.',
        'Konflikt-Reparatur bleibt eine erneute Optimierung über konfliktfreie Alternativen im festen Pool.',
        f'Zielverteilung im aktiven Pool: {capacities}',
        f'Initiale Konflikte in der Erstzuteilung: {initial_conflicts}',
        f'Durch Umverteilung innerhalb des festen Pools repariert: {repaired_count}',
        f'Gesamtscore der finalen konfliktfreien Zuteilung: {round(total_score, 4)}',
        f'Konfliktchecks ausgeführt: {stats["checks_run"]} von maximal {len(applicants) * len(selected_idx)} möglichen Pool-Paaren.',
        f'Cache-Treffer bei Wiederverwendung: {stats["cache_hits"]}',
        f'Aufbauversuche mit wachsendem Kandidatenfenster: {stats["attempts"]} (max. {stats["max_candidates_per_applicant"]} Juroren pro Bewerber parallel betrachtet).',
    ]
    if used_full_scan:
        notes.append('Für diese Runde war am Ende ein Vollscan innerhalb des bereits fixierten aktiven Pools nötig.')
    else:
        notes.append('Für diese Runde reichte ein begrenzter Kandidatenscan innerhalb des fixierten aktiven Pools aus.')
    if impossible_due_to_conflicts:
        notes.append(f'Für {impossible_due_to_conflicts} Bewerber gab es im festen Pool ausschließlich konfliktbehaftete Optionen.')
    if unassigned:
        notes.append('Mindestens ein Bewerber konnte innerhalb des festen aktiven Pools nicht konfliktfrei zugeteilt werden.')

    return AllocationPlan(
        assignments=assignments,
        selected_jurors=[j.full_name for j in selected_jurors],
        juror_loads=juror_loads,
        unassigned_applicants=unassigned,
        notes=notes,
    )
