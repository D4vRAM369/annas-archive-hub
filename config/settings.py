"""
Configuración central del proyecto.
Las credenciales sensibles (Pinata) se leen desde variables de entorno o .env.
"""
import os
from dotenv import load_dotenv
# Cargar variables de entorno desde .env (si existe)
load_dotenv()
# Configuración para domain_tester.py
TIMEOUT = 15
BROWSER_IMPERSONATION = "chrome120"
# Pinata configuration (desde variables de entorno, seguras)
PINATA_API_KEY = os.getenv("PINATA_API_KEY", "")
PINATA_API_SECRET = os.getenv("PINATA_API_SECRET", "")
# Dominios verificables automáticamente (sin Cloudflare)
AUTO_VERIFIABLE = [
    "annas-archive.gl",
    "annas-archive.pk",
    "annas-archive.gd",
    "welib.org"
]
# Dominios con protección Cloudflare (requieren verificación manual)
MANUAL_VERIFY = [
    "z-lib.gl",
    "go-to-library.sk",
    "z-lib.gd",
    "z-library.sk",
    "1lib.sk"
]

# Dominios bloqueados de forma permanente: NUNCA deben aparecer en el reporte
# publicado, sin importar cuántas veces el crawler los redescubra ni qué
# status code devuelvan al testearlos. El filtro se aplica en run.py antes
# de testear, así que ni siquiera se gasta una petición de red contra ellos.
#
# Nivel de confirmación por dominio (documentar SIEMPRE el motivo y la fecha,
# para no perder el contexto en unos meses):
#
#   CONFIRMADO por el usuario (no solo heurística automática):
#     zlibrary.sk - 2026-07-06: redirige a página de "verificación humana"
#                   que induce a copiar/pegar un comando PowerShell malicioso
#                   (patrón ClickFix: iex+irm ejecutando código remoto oculto).
#
#   SOSPECHA razonable por nombre/semántica, NO verificado visitando la
#   página ni con escáner externo (urlscan.io / virustotal.com) — revisar
#   antes de asumir que son maliciosos, podrían ser solo ruido inofensivo
#   del crawler:
#     techblazing.com               - sin relación temática con el proyecto
#     nicsell.com                   - marketplace de dominios, no un espejo
#     pagelearnnext.monster         - patrón típico de spam (.monster + nombre sin sentido)
#     frozensignalnodedust.monster  - mismo patrón que el anterior
#     filter.explorads.com          - subdominio de red publicitaria
#     live.pornamigo.com            - sin relación temática
#     www.google.com                - fallo de captura del crawler, no un espejo
#     search-bits.com               - agregador genérico, sin relación visible
#     push.newsvot.com              - agregador genérico, sin relación visible
#     z-lib.qa                      - 2026-11-02: sitio "Z-Library Project" de terceros (SEO,
#                                     enlaza a Wikipedia, /s/ da 404). Verificado a mano, no oficial.
BLOCKED_DOMAINS = [
    "zlibrary.sk",
    "techblazing.com",
    "nicsell.com",
    "pagelearnnext.monster",
    "frozensignalnodedust.monster",
    "filter.explorads.com",
    "live.pornamigo.com",
    "www.google.com",
    "search-bits.com",
    "push.newsvot.com",
    "z-lib.qa",
]

# ── Apartados fijos del reporte publicado en IPFS ────────────────────────────
# Viajan en current_report.json, así que siguen accesibles aunque caiga GitHub.
ANNAS_ARCHIVE_NOTICE = {
    "status": "shut_down",
    "date": "2026-12-16",
    "summary": "Anna's Archive quedó fuera de línea después de que su equipo de voluntarios perdiera "
               "el acceso a sus servidores, algo que atribuyen a una posible acción judicial o policial. "
               "Su nota de despedida dice que probablemente este sea el final de Anna's Archive, y no hay "
               "fecha anunciada de vuelta.",
    "scam_warning": "Mientras no aparezca un anuncio firmado, cualquiera que diga hablar en nombre de "
                    "Anna's Archive (un 'nuevo dominio oficial', un relanzamiento, una petición de "
                    "donaciones) debe considerarse un fraude.",
    "lapsed_domains_warning": "Algunos dominios antiguos de Anna's Archive muestran ahora una página "
                              "aparcada con publicidad ('Click here to enter'). No hagas clic.",
    # Versión en inglés de los textos (report.html elige según el idioma del navegador)
    "en": {
        "summary": "Anna's Archive went offline after its volunteer team lost access to its servers, "
                   "which they attribute to a suspected enforcement action. Its goodbye note says this "
                   "will likely be the end of Anna's Archive, and no return date has been announced.",
        "scam_warning": "Until a signed announcement appears, anyone claiming to speak for Anna's "
                        "Archive (a 'new official domain', a relaunch, a donation request) should be "
                        "treated as a fraud.",
        "lapsed_domains_warning": "Some old Anna's Archive domains now show a parked page with ads "
                                  "('Click here to enter'). Do not click through.",
    },
    "sources": [
        "https://en.wikipedia.org/wiki/Anna's_Archive",
        "https://cybernews.com/privacy/annas-archive-shutdown/",
        "https://thebookseller.com/news/pirate-site-annas-archive-shut-down",
        "https://betanews.com/article/annas-archive-shuts-down-server-lockout/",
    ],
}

# Acompaña siempre a los dominios aprobados por votación
COMMUNITY_DISCLAIMER = {
    "es": "Enlaces experimentales: no prometen estabilidad y están sujetos a votación para "
          "verificar su legitimidad y utilidad. Que tengan votos no garantiza que sean seguros.",
    "en": "Experimental links: no promise of stability, and subject to a vote on their legitimacy "
          "and usefulness. Having votes does not guarantee they are safe.",
}

# Páginas de la comunidad que indican qué mirrors funcionan
STATUS_TRACKERS = ["https://open-slum.org", "https://open-slum.pages.dev"]

# Bibliotecas gratuitas y legales con descarga completa (al menos del dominio público).
# Se excluyen a propósito servicios solo de préstamo (eBiblio, Libby).
LEGAL_LIBRARIES = [
    # "content" en español; "content_en" en inglés (report.html elige según el idioma)
    {"name": "Internet Archive / Open Library",
     "urls": ["https://archive.org/details/texts", "https://openlibrary.org/"],
     "content": "Millones de libros: descarga libre si son de dominio público, préstamo digital para el resto",
     "content_en": "Millions of books: free downloads for the public domain, digital lending for the rest"},
    {"name": "Project Gutenberg", "urls": ["https://www.gutenberg.org/"],
     "content": "Más de 70.000 ebooks de dominio público",
     "content_en": "70,000+ public-domain ebooks"},
    {"name": "Standard Ebooks", "urls": ["https://standardebooks.org/"],
     "content": "Ebooks de dominio público cuidadosamente editados",
     "content_en": "Carefully edited public-domain ebooks"},
    {"name": "Wikisource", "urls": ["https://wikisource.org/"],
     "content": "Textos de dominio público en muchos idiomas",
     "content_en": "Public-domain texts in many languages"},
    {"name": "HathiTrust", "urls": ["https://www.hathitrust.org/"],
     "content": "Fondos digitalizados de bibliotecas universitarias, texto completo si son de dominio público",
     "content_en": "Digitized academic library collections, full text for the public domain"},
    {"name": "DOAB / OAPEN", "urls": ["https://www.doabooks.org/", "https://library.oapen.org/"],
     "content": "Libros académicos de acceso abierto revisados por pares",
     "content_en": "Peer-reviewed open-access academic books"},
    {"name": "arXiv / Unpaywall / CORE",
     "urls": ["https://arxiv.org/", "https://unpaywall.org/", "https://core.ac.uk/"],
     "content": "Artículos y preprints de acceso abierto, y versiones gratuitas legales de artículos de pago",
     "content_en": "Open-access papers and preprints, and legal free versions of paywalled papers"},
]

# URLs de open-slum para rastrear
OPEN_SLUM_URLS = STATUS_TRACKERS
# Votación en GitHub: votos netos para aprobar (o, en negativo, rechazar) un dominio
VOTE_THRESHOLD = 3
# Antigüedad mínima de la cuenta que vota: dificulta votar con cuentas creadas al momento
MIN_VOTER_ACCOUNT_DAYS = 30
VOTE_LABEL = "domain-vote"
VOTES_URL = f"https://github.com/D4vRAM369/annas-archive-hub/issues?q=label%3A{VOTE_LABEL}"
VOTES_WEB_URL = "https://d4vram369.github.io/annas-archive-hub/report.html#community"
# Archivos de datos
DATA_DIR = "data"
DOMAINS_FILE = f"{DATA_DIR}/domains.json"
IPFS_HASH_FILE = f"{DATA_DIR}/ipfs_hash.txt"
# IPFS Gateway local
IPFS_GATEWAY = "http://localhost:8080/ipfs/"
# ── Fuentes sociales ──────────────────────────────────────────────────────────
# Subreddits a rastrear (API JSON pública, sin auth)
REDDIT_SUBREDDITS = [
    "Annas_Archive",
    "DataHoarder",
    "Piracy",
    "opendirectories",
]
# Términos de búsqueda para Reddit
REDDIT_QUERIES = [
    "anna archive mirror",
    "annas-archive new domain",
    "anna archive link",
]
# Instancias de Nitter (frontend público de X/Twitter, sin API key)
NITTER_INSTANCES = [
    "https://nitter.privacydev.net",
    "https://nitter.poast.org",
    "https://nitter.woodland.cafe",
]
NITTER_QUERIES = [
    "annas-archive new",
    "anna archive mirror site",
    "annasarchive link",
]
# Canales de Telegram — VACÍO POR DEFECTO.
#
# La mayoría de canales que usan el nombre "Anna's Archive" en Telegram
# son spam, impostores o bots inactivos. Añade aquí SOLO canales que hayas
# verificado manualmente que son legítimos y activos.
#
# Formato: solo el @username sin la arroba (ej: "mi_canal_verificado")
TELEGRAM_CHANNELS: list[str] = []
# Palabras que indican que un mensaje de Telegram es spam o irrelevante.
# Si el mensaje contiene alguna de estas palabras → se descarta.
TELEGRAM_SPAM_KEYWORDS = [
    "earn money", "ganar dinero", "investment", "crypto", "bitcoin",
    "subscribe to premium", "join our vip", "click here to unlock",
    "18+", "adult", "casino", "betting", "forex", "trading signal",
    "contact admin", "dm for access", "pay to access",
    "telegram bot", "@bot", "promoción", "oferta", "gratis por tiempo",
]
# Instancias de Mastodon con API pública
MASTODON_INSTANCES = [
    "https://mastodon.social",
]
# Hashtags sin almohadilla. La búsqueda de texto exige cuenta; los hashtags son públicos.
MASTODON_TAGS = ["annasarchive", "libgen", "zlibrary"]
# Instancias de Lemmy: se usa la primera que responda (el contenido está federado)
LEMMY_INSTANCES = ["https://lemmy.world", "https://lemmy.dbzer0.com"]
LEMMY_QUERIES = ["libgen", "annas-archive", "z-library"]
# Artículos de Wikipedia en inglés cuya ficha lista dominios oficiales
WIKIPEDIA_PAGES = ["Anna's_Archive", "Library_Genesis", "Z-Library"]
