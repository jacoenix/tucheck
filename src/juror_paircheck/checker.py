from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

from .models import CheckResult, PairRow, SearchHit
from .repositum import fetch_item_metadata, find_researcher_profile, search_person, search_query


def _full(first: str, last: str) -> str:
    return ' '.join([x for x in [first.strip(), last.strip()] if x]).strip()


def _norm(text: str) -> str:
    text = unicodedata.normalize('NFKD', text or '')
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower()


def _tokens(text: str) -> list[str]:
    return re.findall(r'[a-z0-9]+', _norm(text))


def _has_person(hit: SearchHit, first: str, last: str) -> bool:
    toks = _tokens(hit.authors_text)
    first_n = _norm(first).split()[0] if first.strip() else ''
    last_n = _norm(last).split()[-1] if last.strip() else ''
    if not last_n or last_n not in toks:
        return False
    if not first_n:
        return True
    if first_n in toks:
        return True
    return any(SequenceMatcher(None, first_n, tok).ratio() >= 0.8 for tok in toks)


def _dedupe_hits(hits: list[SearchHit]) -> list[SearchHit]:
    out: list[SearchHit] = []
    seen: set[str] = set()
    for hit in hits:
        if hit.url in seen:
            continue
        seen.add(hit.url)
        out.append(hit)
    return out


def _combined_hits(pair: PairRow) -> list[SearchHit]:
    query = f'{pair.applicant_last} {pair.juror_last}'.strip()
    hits = search_query(query)
    return [
        hit for hit in hits
        if _has_person(hit, pair.applicant_first, pair.applicant_last)
        and _has_person(hit, pair.juror_first, pair.juror_last)
    ]


def _shared_hits_from_individual_search(pair: PairRow) -> list[SearchHit]:
    applicant_name = _full(pair.applicant_first, pair.applicant_last)
    juror_name = _full(pair.juror_first, pair.juror_last)
    applicant_hits = [hit for hit in search_person(applicant_name) if _has_person(hit, pair.applicant_first, pair.applicant_last)]
    juror_hits = [hit for hit in search_person(juror_name) if _has_person(hit, pair.juror_first, pair.juror_last)]
    juror_urls = {hit.url for hit in juror_hits}
    return [hit for hit in applicant_hits if hit.url in juror_urls]


def _person_name_matches(text: str, first: str, last: str) -> bool:
    toks = _tokens(text)
    first_n = _norm(first).split()[0] if first.strip() else ''
    last_n = _norm(last).split()[-1] if last.strip() else ''
    if not last_n or last_n not in toks:
        return False
    if not first_n:
        return True
    if first_n in toks:
        return True
    return any(SequenceMatcher(None, first_n, tok).ratio() >= 0.8 for tok in toks)


def _org_root(affiliation: str) -> str:
    m = re.search(r'(E\d{3})', affiliation or '')
    return m.group(1) if m else _norm(affiliation)


def _same_institute(pair: PairRow) -> list[SearchHit]:
    applicant_name = _full(pair.applicant_first, pair.applicant_last)
    juror_name = _full(pair.juror_first, pair.juror_last)
    applicant = find_researcher_profile(applicant_name)
    juror = find_researcher_profile(juror_name)
    if not applicant or not juror:
        return []
    if not applicant.affiliation or not juror.affiliation:
        return []
    if _org_root(applicant.affiliation) != _org_root(juror.affiliation):
        return []
    org_title = applicant.affiliation if len(applicant.affiliation) <= len(juror.affiliation) else juror.affiliation
    org_url = applicant.affiliation_url or juror.affiliation_url or applicant.url or juror.url
    details = f"Gleiches Institut: {applicant.full_name} ({applicant.affiliation}) | {juror.full_name} ({juror.affiliation})"
    return [
        SearchHit(title=org_title, url=org_url, authors_text=details, kind='institute'),
    ]


def _advisor_supervision_hits(pair: PairRow) -> list[SearchHit]:
    applicant_name = _full(pair.applicant_first, pair.applicant_last)
    applicant_hits = [hit for hit in search_person(applicant_name) if _has_person(hit, pair.applicant_first, pair.applicant_last)]
    out: list[SearchHit] = []
    for hit in applicant_hits:
        meta = fetch_item_metadata(hit.url)
        publication_type = meta.get('publication_type', '')
        if 'thesis' not in publication_type.lower() and 'hochschulschrift' not in publication_type.lower():
            continue
        advisor = meta.get('advisor', '')
        if not advisor:
            continue
        if not _person_name_matches(advisor, pair.juror_first, pair.juror_last):
            continue
        authors = meta.get('authors', '')
        if authors and not _person_name_matches(authors, pair.applicant_first, pair.applicant_last):
            continue
        org_unit = meta.get('org_unit', '')
        title = meta.get('title') or hit.title
        details = f"Betreuung: {advisor}"
        if org_unit:
            details += f" | Organisation: {org_unit}"
        out.append(SearchHit(title=title, url=hit.url, authors_text=details, kind='supervision'))
    return out


def check_pair(pair: PairRow) -> CheckResult:
    shared_hits = _dedupe_hits(_combined_hits(pair) + _shared_hits_from_individual_search(pair))
    supervision_hits = _advisor_supervision_hits(pair)
    institute_hits = _same_institute(pair)
    all_hits = _dedupe_hits(shared_hits + supervision_hits + institute_hits)
    if all_hits:
        top = all_hits[0]
        reason = ''
        if not shared_hits and supervision_hits:
            reason = 'Betreuung in reposiTUm-Thesis gefunden.'
        elif not shared_hits and not supervision_hits and institute_hits:
            reason = 'Gleiches Institut in reposiTUm-Profilen gefunden.'
        return CheckResult(
            conflict='Ja',
            reason=reason,
            evidence=top.url,
            hits=all_hits,
        )

    return CheckResult(
        conflict='Nein',
        reason='Kein eindeutiger gemeinsamer reposiTUm-Treffer, Betreuungs- oder Institutsmatch gefunden.',
        evidence='',
        hits=[],
    )
