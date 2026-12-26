#!/usr/bin/env python3
"""
Script principal de ejecución automática.
Actualiza dominios desde todas las fuentes y publica en IPFS.
Optimizado para GitHub Actions y sincronización con la DB.
"""

import os
import sys
import re
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.settings import AUTO_VERIFIABLE, COMMUNITY_DISCLAIMER, MANUAL_VERIFY, VOTES_URL
from core.community_votes import open_vote_issues, sync_votes
from core.domain_tester import DomainTester, is_blocked
from core.open_slum_crawler import crawl_open_slum
from core.social_crawler import SocialCrawler
from core.ipfs_publisher import IPFSPublisher, browser_url
from core.voter import Voter
from core.wikipedia_crawler import crawl_wikipedia


def update_readme(cid):
    """Actualiza el CID en los archivos README (inglés y español)."""
    files = ["README.md", "README.es.md"]

    for filename in files:
        if not os.path.exists(filename):
            continue

        with open(filename, "r", encoding="utf-8") as f:
            content = f.read()

        # Regex para encontrar el CID (asumiendo formato Qm...)
        # Busca patrones tipo `**Current CID:** `Qm...` o `CID actual: `Qm...`
        new_content = re.sub(
            r"((?:Current CID:|CID actual:)\*\*? `)(Qm[a-zA-Z0-9]+)(`)",
            r"\1" + cid + r"\3",
            content
        )

        # También actualizar los links de IPFS en las tablas
        new_content = re.sub(
            r"/ipfs/Qm[a-zA-Z0-9]+",
            f"/ipfs/{cid}",
            new_content
        )

        # Fila "inbrowser.link": subdominio con CID v1, distinto formato que /ipfs/Qm...
        new_content = re.sub(
            r"https://baf[a-z2-7]+\.ipfs\.inbrowser\.link/", browser_url(cid), new_content
        )

        if content != new_content:
            with open(filename, "w", encoding="utf-8") as f:
                f.write(new_content)
            print(f"[+] {filename} actualizado con el nuevo CID")
        else:
            print(f"[*] {filename} ya estaba actualizado o no se encontró el patrón")


_T = {
    "en": dict(d="Domain", s="Status", ok="✅ Active", dead="> ⛔ No working domain right now: any that still answer only show a shutdown notice or a parked/ad page, so they are not listed. Anna's Archive shut down on December 16, 2026 (see the notice above).", libgen="Libgen (related service)",
               zl="Z-Library (related service)",
               com="Community-voted (experimental)", vote="Vote on pending domains",
               man="> ⚠️ Z-Library mirrors {m} require opening in a browser due to Cloudflare protection (listed as `manual_verify` in the report).",
               geo="> 🌍 Domains are verified from GitHub servers (USA). Your ISP/country may block some (e.g. `.gd`/`.li` in Spain): try another."),
    "es": dict(d="Dominio", s="Estado", ok="✅ Activo", dead="> ⛔ Ningún dominio funciona ahora mismo: los que aún responden solo muestran un aviso de cierre o una página aparcada con publicidad, así que no se listan. Anna's Archive cerró el 16 de diciembre de 2026 (ver el aviso de arriba).", libgen="Libgen (servicio relacionado)",
               zl="Z-Library (servicio relacionado)",
               com="Votados por la comunidad (experimental)", vote="Votar dominios pendientes",
               man="> ⚠️ Los espejos de Z-Library {m} requieren abrirse en el navegador por protección Cloudflare (van como `manual_verify` en el reporte).",
               geo="> 🌍 Los dominios se verifican desde servidores de GitHub (EE.UU.). Tu ISP/país puede bloquear alguno (p. ej. `.gd`/`.li` en España): prueba otro."),
}


def render_domains(by_service, manual, lang, shutdown=None, community=None):
    """Markdown de las tablas por servicio. Los z-lib de manual_verify se suman a Z-Library.

    `shutdown` (servicio -> [url]) son dominios que responden pero no como biblioteca
    (aviso de cierre o dominio aparcado con publicidad). NO se listan: enlazarlos podría
    mandar al lector a anuncios o algo peor. Si un servicio solo tiene de esos, su tabla
    se sustituye por un aviso. Anna's Archive cerró, así que sin activos muestra siempre
    el aviso, aunque sus dominios ya ni respondan.
    """
    t = _T[lang]
    shutdown = shutdown or {}
    host = lambda u: u.replace("https://", "").rstrip("/")
    link = lambda h: f"[{h}](https://{h}/)"  # clicable en GitHub y en GitHub Pages

    def table(title, service, urls):
        active = sorted({host(u) for u in urls})
        if not active:
            if service == "annas_archive" or shutdown.get(service):
                return f"### {title}\n\n{t['dead']}\n\n"
            return ""  # sin filas no hay tabla (la nota de manual_verify sigue abajo)
        rows = "".join(f"| {link(h)} | {t['ok']} |\n" for h in active)
        return f"### {title}\n\n| {t['d']} | {t['s']} |\n|--------|--------|\n{rows}\n"

    zl = list(by_service.get("zlibrary", []))
    out = table("Anna's Archive", "annas_archive", by_service.get("annas_archive", []))
    out += table(t["libgen"], "libgen", by_service.get("libgen", []))
    out += table(t["zl"], "zlibrary", zl)
    if community:
        out += table(t["com"], "community", community)
        out += f"> 🧪 {COMMUNITY_DISCLAIMER[lang]} [{t['vote']}]({VOTES_URL})\n\n"
    return out + t["man"].format(m=", ".join(link(d) for d in manual)) + "\n" + t["geo"] + "\n"


def update_readme_domains(by_service, manual, shutdown=None, community=None):
    """Reescribe la zona entre <!-- DOMAINS:START/END -->.

    Si no respondió NINGÚN servicio no toca nada: suele ser un fallo de red del runner,
    no un cambio real. Que falte solo Anna's Archive no impide actualizar los demás.
    """
    shutdown = shutdown or {}
    if not any(by_service.values()) and not any(shutdown.values()):
        print("[!] Ningún servicio respondió: tablas del README sin cambios")
        return
    for filename, lang in (("README.md", "en"), ("README.es.md", "es")):
        if not os.path.exists(filename):
            continue
        with open(filename, encoding="utf-8") as f:
            content = f.read()
        new = re.sub(
            r"(<!-- DOMAINS:START -->\n).*?(<!-- DOMAINS:END -->)",
            lambda m: m.group(1) + render_domains(by_service, manual, lang, shutdown, community) + m.group(2),
            content, flags=re.S,
        )
        if new != content:
            with open(filename, "w", encoding="utf-8") as f:
                f.write(new)
            print(f"[+] {filename}: tablas de dominios regeneradas")


def main():
    print("=" * 50)
    print("   ANNA'S ARCHIVE HUB - EJECUCIÓN AUTOMÁTICA")
    print("=" * 50)
    print(f"Timestamp: {datetime.now()}\n")

    voter = Voter()
    publisher = IPFSPublisher()

    # Los votos se recuentan antes de probar: lo aprobado se publica en esta misma ejecución
    sync_votes(voter)

    # 1. Rastrear candidatos
    print("[1/5] Rastreando candidatos...")
    slum_domains = crawl_open_slum()
    wiki_domains = crawl_wikipedia()
    sc = SocialCrawler()
    social_domains = sc.crawl_all()

    # 2. Obtener dominios conocidos de la base de datos. Se prueban todos, verificados o no:
    # así un mirror no desaparece solo porque los crawlers dejen de mencionarlo.
    known_domains = list(voter.domains)
    print(f"  [+] Dominios conocidos en DB: {len(known_domains)}")

    # Origen fiable: fuentes vigiladas y lo que ya conocíamos, salvo lo pendiente de votación
    vetted = {*slum_domains, *wiki_domains, *AUTO_VERIFIABLE, *MANUAL_VERIFY,
              *(d for d, info in voter.domains.items() if info.get("proposed_by") != "needs-review")}
    tester = DomainTester(trusted=voter.get_verified(), vetted=vetted)

    # 3. Consolidar y Probar
    # Combinamos: estáticos + conocidos en DB + nuevos candidatos de crawlers
    all_candidates = list(dict.fromkeys(
        slum_domains + wiki_domains + social_domains + list(AUTO_VERIFIABLE) + known_domains
    ))

    # Filtrar bloqueados ANTES de testear: ni siquiera queremos gastar una
    # petición de red contra un dominio ya confirmado como malicioso o ruido.
    blocked_found = [d for d in all_candidates if is_blocked(d)]
    if blocked_found:
        print(f"  [!] Ignorando {len(blocked_found)} dominio(s) bloqueado(s): {blocked_found}")
    rejected = set(voter.get_rejected())
    all_candidates = [d for d in all_candidates if not is_blocked(d) and d not in rejected]

    print(f"\n[2/5] Probando {len(all_candidates)} dominios...")
    active = tester.test_multiple(all_candidates)
    print(f"  [+] Activos encontrados: {len(active)}")

    # 4. Auto-proponer nuevos al sistema de votos
    # Si un crawler encontró algo que no teníamos, lo metemos en la DB
    for url in active:
        domain = url.replace("https://", "").split('/')[0]
        if domain not in AUTO_VERIFIABLE and domain not in known_domains:
            voter.propose(domain, proposed_by="auto-crawler")

    # Dudosos: no se publican. Se abre una votación en GitHub para que decida la comunidad
    if tester.review:
        print(f"  [🔎] Pendientes de revisión: {tester.review}")
    for host in tester.review:
        if host not in rejected:
            voter.send_to_review(host)
    open_vote_issues(voter)

    # 5. Publicar en IPFS
    print("\n[3/5] Publicando en IPFS...")
    try:
        hash_id = publisher.publish_report(active, MANUAL_VERIFY, tester.by_service,
                                           shutdown=tester.shutdown, community=tester.community)
    except Exception as e:
        print(f"[!] Excepción inesperada en publish_report: {e}")
        hash_id = None

    # El workflow lee esto DESPUÉS de guardar los datos, para acabar en rojo y avisar.
    # Sin credenciales de Pinata publicar es opcional y no cuenta como fallo.
    publish_failed = hash_id is None and bool(publisher.pinata_key and publisher.pinata_secret)
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"publish_failed={str(publish_failed).lower()}\n")

    if hash_id is None:
        print("[!] No se obtuvo CID nuevo (Pinata falló y no hay daemon IPFS local).")
        print("[!] Manteniendo el CID anterior si existe. El pipeline continúa.")
        previous = publisher.get_current_hash()
        if previous:
            print(f"[*] CID anterior conservado: {previous}")
            hash_id = previous
        else:
            print("[!] No hay CID previo. Los steps siguientes que dependan de él pueden fallar.")

    if hash_id:
        print(f"  [+] CID: {hash_id}")
        # 6. Actualizar README
        print("\n[4/5] Actualizando documentación...")
        update_readme(hash_id)
        update_readme_domains(tester.by_service, MANUAL_VERIFY, tester.shutdown, tester.community)
    else:
        print("  [!] Error al publicar en IPFS")

    # 7. Guardar log
    print("\n[5/5] Guardando log...")
    os.makedirs("logs", exist_ok=True)
    with open("logs/update.log", "a") as f:
        f.write(
            f"{datetime.now()} | cid={hash_id} | activos={len(active)}"
            f" | slum={len(slum_domains)} | wiki={len(wiki_domains)} | social={len(social_domains)}\n"
        )

    print("\n✅ Ejecución completada")


if __name__ == "__main__":
    main()