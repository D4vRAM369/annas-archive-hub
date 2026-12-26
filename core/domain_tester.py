"""
Módulo para probar dominios usando curl_cffi (impersonación de navegador)
Incluye rastreador de open-slum.org para descubrir nuevos dominios automáticamente.
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from curl_cffi import requests
from config.settings import (
    AUTO_VERIFIABLE, BLOCKED_DOMAINS, BROWSER_IMPERSONATION, MANUAL_VERIFY, TIMEOUT,
)


_BLOCKED_DOMAINS = [
    "techblazing.com",
    "google.com",
    "facebook.com",
    "twitter.com",
    "youtube.com",
    "reddit.com",
    "wikipedia.org",
    "amazon.com",
    "cloudflare.com",
    "github.com",
    "ipfs.io",
    "dweb.link",
]


def is_blocked(host):
    """True si el host, o un dominio del que cuelga, está bloqueado."""
    host = (host or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in (*BLOCKED_DOMAINS, *_BLOCKED_DOMAINS))


# Huellas por servicio: (regex sobre host final, regex sobre el HTML).
# Un dominio solo cuenta como Anna's Archive si el host final O el contenido lo confirman.
_FINGERPRINTS = {
    "annas_archive": (r"annas?-?archive", r"Anna[’'`]?s Archive|annas-archive"),
    "libgen": (r"libgen|librarygenesis", r"Library Genesis|Libgen"),
    # z-lib.qa es un clon SEO y está en BLOCKED_DOMAINS; el resto se acepta por host.
    "zlibrary": (r"z-?lib|1lib|go-to-library|welib", r"Z-Library|1lib"),
}


def classify(final_url, text):
    """Devuelve 'annas_archive' | 'libgen' | 'zlibrary' | None (no reconocido).

    Prioridad: host final (tras redirecciones) y luego <title> de la página.
    El cuerpo NO se usa: libgen/z-lib enlazan a Anna's y daban falsos positivos.
    """
    host = urlparse(final_url).netloc.lower()
    for service, (host_re, _) in _FINGERPRINTS.items():
        if re.search(host_re, host):
            return service
    m = re.search(r"<title[^>]*>(.*?)</title>", text or "", re.I | re.S)
    title = m.group(1) if m else ""
    for service, (_, title_re) in _FINGERPRINTS.items():
        if re.search(title_re, title, re.I):
            return service
    return None


# classify() dice a qué servicio SE PARECE un sitio; esto dice si nos fiamos para publicarlo.
# Se exige el nombre exacto justo antes del TLD: "libgen.la" sí, "libgen-login.sk" o
# "libgen.evil.sk" no. Los mirrors nuevos con otro TLD se siguen descubriendo solos.
# Z-Library es la más suplantada (zlibrary.sk era ClickFix y tenía el nombre exacto): salvo
# welib, solo valen los hosts de config/settings.py. El resto lo decide la votación.
_TRUSTED_NAMES = {
    "annas_archive": r"annas?-?archive",
    "libgen": r"libgen|librarygenesis",
    "zlibrary": r"welib",
}


def is_trusted_host(service, host):
    """True si el host puede publicarse sin revisión humana."""
    host = (host or "").lower().rstrip(".")
    if host in (*AUTO_VERIFIABLE, *MANUAL_VERIFY):
        return True
    return re.fullmatch(rf"(?:[a-z0-9-]+\.)*(?:{_TRUSTED_NAMES[service]})\.[a-z]+", host) is not None


# Señales de que el sitio funciona como biblioteca (no solo que responde).
# Anna's Archive cerró el 2026-12-16 y sus dominios restantes sirven una página
# de despedida con HTTP 200: sin esto el verificador los marcaba "activos".
# La portada real tiene buscador (/search) y enlaces a fichas (/md5/...).
_LIVE_MARKERS = {
    "annas_archive": r"""(?:href|action)\s*=\s*["'](?:https?://[^"'/]+)?/(?:search|md5/)""",
}

# Solo para etiquetar el motivo en el log; la decisión la toma la ausencia de _LIVE_MARKERS.
_SHUTDOWN_PHRASES = (
    r"end of Anna|goodbye|farewell|shut(?:ting)?\s*down|has\s+closed|"
    r"no longer (?:available|operat)|signed announcement"
)
# Dominio caducado/aparcado que sirve publicidad (visto en annas-archive.li el
# 2026-12-18: "Click here to enter" + scripts de una red de anuncios de terceros).
_PARKED_PHRASES = r"click here to enter|[?&]tr_uuid=|domain (?:is )?for sale|parked domain|domain (?:is )?parked"


def is_shutdown_page(service, text):
    """True si la página responde pero no es una biblioteca que funciona.

    Con marcadores de sitio vivo (Anna's) se exige alguno. Sin ellos (libgen, zlibrary)
    solo se descartan las páginas con señales claras de dominio aparcado.
    """
    marker = _LIVE_MARKERS.get(service)
    if marker is None:
        return re.search(_PARKED_PHRASES, text or "", re.I) is not None
    return re.search(marker, text or "", re.I) is None


def shutdown_reason(text):
    """Texto corto para el log: por qué la página no es una biblioteca que funciona."""
    if re.search(_PARKED_PHRASES, text or "", re.I):
        return "dominio aparcado/publicidad"
    if re.search(_SHUTDOWN_PHRASES, text or "", re.I):
        return "página de despedida"
    return "sin buscador"


class DomainTester:
    """
    Clase que prueba si un dominio está activo.
    Usa impersonación de navegador para evitar bloqueos.
    """

    def __init__(self, trusted=(), vetted=None):
        # hosts aprobados por votación: se publican aparte, como experimentales
        self.trusted = set(trusted)
        # Dominios de origen fiable. Si se indica, un nombre exacto visto solo en fuentes
        # abiertas (donde cualquiera puede escribir) también necesita revisión.
        self.vetted = vetted
        self.community = []
        self.active_domains = []
        self.inactive_domains = []
        # servicio -> [url activa]; solo dominios cuyo contenido/host se reconoce
        self.by_service = {}
        # servicio -> [url]; responden pero no como biblioteca (aviso de cierre, dominio aparcado...)
        self.shutdown = {}
        # hosts que parecen un servicio conocido pero necesitan revisión humana
        self.review = []

    def test_domain(self, domain, retries=2):
        """
        Prueba un dominio individual con reintentos.

        Args:
            domain: El dominio a probar (ej: "annas-archive.gl")
            retries: Número de reintentos ante fallos de red o errores HTTP temporales.

        Returns:
            str: La URL activa si funciona, None si no.
        """
        url = f"https://{domain}"

        for attempt in range(retries + 1):
            try:
                # La magia está aquí: impersonate engaña a Cloudflare
                response = requests.get(
                    url,
                    timeout=TIMEOUT,
                    impersonate=BROWSER_IMPERSONATION,
                    allow_redirects=True
                )

                # Solo 2xx/3xx = dominio usable
                if response.status_code < 400:
                    # El destino manda: un candidato limpio puede redirigir a uno bloqueado
                    final_host = urlparse(response.url).hostname
                    if is_blocked(final_host):
                        print(f"  ⛔ {domain} -> redirige a {final_host} (bloqueado, descartado)")
                        return None
                    service = classify(response.url, response.text)
                    if service is None:
                        print(f"  ⚠️ {domain} -> {response.status_code} (no reconocido, descartado)")
                        return None
                    host = final_host.lower().removeprefix("www.")
                    reliable = is_trusted_host(service, host) and (
                        self.vetted is None or domain in self.vetted or host in self.vetted)
                    if not reliable and host not in self.trusted:
                        print(f"  🔎 {domain} -> {host} (parece {service}, pendiente de revisión)")
                        self.review.append(host)
                        return None
                    if is_shutdown_page(service, response.text):
                        reason = shutdown_reason(response.text)
                        print(f"  ⚰️ {domain} -> {response.status_code} ({service}, {reason}: no funciona, descartado)")
                        self.shutdown.setdefault(service, []).append(response.url)
                        return None
                    print(f"  ✅ {domain} -> {response.status_code} ({service})")
                    if reliable:
                        self.by_service.setdefault(service, []).append(response.url)
                    else:
                        self.community.append(response.url)
                    return response.url  # Puede ser la URL final tras redirección
                elif attempt < retries and (response.status_code == 429 or response.status_code >= 500):
                    print(f"  [!] {domain} -> {response.status_code} (temporal), reintentando...")
                    time.sleep(2 * (attempt + 1))
                else:
                    print(f"  ❌ {domain} -> {response.status_code} (inactivo)")
                    return None

            except Exception as e:
                if attempt < retries:
                    print(f"  [!] {domain} falló (intento {attempt+1}), reintentando...")
                    continue
                print(f"  ❌ {domain} -> Error final: {str(e)[:50]}")

        return None

    def test_multiple(self, domains):
        """
        Prueba una lista de dominios.

        Args:
            domains: Lista de dominios a probar.

        Returns:
            list: URLs activas.
        """
        self.active_domains = []
        self.by_service = {}
        self.shutdown = {}
        self.review = []
        self.community = []

        # En paralelo: casi todo el tiempo se va esperando a dominios que no contestan
        with ThreadPoolExecutor(max_workers=8) as pool:
            urls = pool.map(self.test_domain, [d for d in domains if not is_blocked(d)])
            self.active_domains = list(dict.fromkeys(u for u in urls if u))

        # Varios dominios pueden acabar en el mismo; y con orden fijo el informe no cambia porque sí
        self.by_service = {k: sorted(set(v)) for k, v in sorted(self.by_service.items())}
        self.shutdown = {k: sorted(set(v)) for k, v in sorted(self.shutdown.items())}
        self.review = sorted(set(self.review))
        self.community = sorted(set(self.community))

        return self.active_domains
    
