from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from .models import ResearcherProfile, SearchHit

BASE_URL = 'https://repositum.tuwien.at'


def _norm(text: str) -> str:
    text = unicodedata.normalize('NFKD', text or '')
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return ' '.join(text.lower().replace(',', ' ').split())


def search_person(name: str, timeout: int = 20) -> list[SearchHit]:
    return search_query(f'"{name}"', timeout=timeout)


def search_query(query: str, timeout: int = 20) -> list[SearchHit]:
    url = f'{BASE_URL}/simple-search?query={quote(query)}'
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    return parse_hits(response.text)


def parse_hits(html: str) -> list[SearchHit]:
    soup = BeautifulSoup(html, 'html.parser')
    hits: list[SearchHit] = []
    seen: set[str] = set()
    for anchor in soup.select('a[href*="/handle/20.500.12708/"]'):
        href = anchor.get('href') or ''
        if '/handle/20.500.12708/' not in href:
            continue
        if href in seen:
            continue
        seen.add(href)
        row = anchor.find_parent('tr')
        row_text = row.get_text(' | ', strip=True) if row else anchor.get_text(' ', strip=True)
        row_text = re.sub(r'^\s*\d+\s*\|\s*', '', row_text)
        title = anchor.get_text(' ', strip=True) or row_text[:240]
        title = re.sub(r'^\s*\d+\s*\|\s*', '', title)
        hits.append(SearchHit(title=title[:500], url=BASE_URL + href, authors_text=row_text[:1000], kind='publication'))
    return hits


@lru_cache(maxsize=1024)
def fetch_item_metadata(url: str, timeout: int = 20) -> dict[str, str]:
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, 'html.parser')
    text = soup.get_text('\n', strip=True).replace('\xad', '')

    def extract(pattern: str) -> str:
        m = re.search(pattern, text, re.S)
        return ' '.join(m.group(1).split()) if m else ''

    title = extract(r'Title:\s+(.*?)\s+-\s+Citation:')
    if not title and soup.title:
        title = soup.title.get_text(' ', strip=True).replace('reposiTUm:', '').strip()

    return {
        'title': title,
        'authors': extract(r'Authors:\s+(.*?)\s+-\s+Advisor:'),
        'advisor': extract(r'Advisor:\s+(.*?)\s+-\s+Organisational Unit:'),
        'org_unit': extract(r'Organisational Unit:\s+(.*?)\s+-\s+Date \(published\):'),
        'publication_type': extract(r'Publication Type:\s+(.*?)\s+Language:'),
    }


@lru_cache(maxsize=512)
def fetch_researcher_profile(url: str, timeout: int = 20) -> ResearcherProfile | None:
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, 'html.parser')
    text = soup.get_text('\n', strip=True).replace('\xad', '')
    m = re.search(r'Main Affiliation\s+Organisationszuordnung\s+(.+?)(?:\s+ORCID\s+|\s+Claim Researcher Page\s+|\s+Emails:|$)', text, re.S)
    affiliation = ' '.join(m.group(1).split()) if m else ''
    affiliation_url = ''
    for a in soup.select('a[href]'):
        href = a.get('href') or ''
        txt = ' '.join(a.get_text(' ', strip=True).split())
        if href.startswith('/cris/uuid/') and txt and (txt == affiliation or txt in affiliation or affiliation in txt):
            affiliation_url = BASE_URL + href
            break
    if not affiliation_url:
        for a in soup.select('a[href]'):
            href = a.get('href') or ''
            txt = ' '.join(a.get_text(' ', strip=True).split())
            if href.startswith('/cris/uuid/') and txt:
                affiliation_url = BASE_URL + href
                break
    title = soup.title.get_text(' ', strip=True) if soup.title else ''
    full_name = title.replace('reposiTUm:', '').strip() if title else ''
    return ResearcherProfile(full_name=full_name, url=url, affiliation=affiliation, affiliation_url=affiliation_url)


@lru_cache(maxsize=256)
def find_researcher_profile(full_name: str, timeout: int = 20) -> ResearcherProfile | None:
    url = f'{BASE_URL}/simple-search?query={quote(chr(34) + full_name + chr(34))}'
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, 'html.parser')
    target = _norm(full_name)
    seen: set[str] = set()
    for anchor in soup.select('a[href*="/cris/rp/"]'):
        href = anchor.get('href') or ''
        if not href.startswith('/cris/rp/'):
            continue
        if href in seen:
            continue
        seen.add(href)
        profile = fetch_researcher_profile(BASE_URL + href, timeout=timeout)
        if not profile:
            continue
        profile_name = _norm(profile.full_name)
        if target == profile_name:
            return profile
        # handle 'Last, First'
        parts = target.split()
        if len(parts) >= 2:
            swapped = _norm(f"{parts[-1]}, {' '.join(parts[:-1])}")
            if swapped == profile_name:
                return profile
    return None
