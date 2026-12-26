"""Lee los dominios oficiales de la ficha (infobox) de Wikipedia."""

import re

from curl_cffi import requests

from config.settings import WIKIPEDIA_PAGES
from core.domain_extractor import extract_domains

_API = "https://en.wikipedia.org/w/api.php"
_HEADERS = {"User-Agent": "anna-archive-hub/1.0 (domain tracker; educational)"}
# Solo el campo "website": el resto del artículo cita dominios antiguos o embargados
_WEBSITE = re.compile(r"\|\s*(?:website|url)\s*=(.*?)(?=\n\s*(?:\|[^|\n]*=|\}\}))", re.S | re.I)


def crawl_wikipedia() -> list[str]:
    """Devuelve dominios candidatos. Un fallo de red devuelve lo que haya, sin lanzar error."""
    found = set()
    for page in WIKIPEDIA_PAGES:
        params = {"action": "parse", "page": page, "prop": "wikitext", "section": 0,
                  "format": "json", "formatversion": 2}
        try:
            r = requests.get(_API, params=params, headers=_HEADERS, timeout=15)
            if r.status_code != 200:
                print(f"  [!] Wikipedia {page}: HTTP {r.status_code}")
                continue
            text = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", r.json()["parse"]["wikitext"], flags=re.S)
            field = _WEBSITE.search(text)
            if field:
                found.update(extract_domains(field.group(1), require_context=False))
        except Exception as e:
            print(f"  [!] Wikipedia {page}: {type(e).__name__}: {str(e)[:80]}")
    print(f"  [Wikipedia] {len(found)} candidatos")
    return sorted(found)
