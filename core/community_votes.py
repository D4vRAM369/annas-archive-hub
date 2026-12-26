"""
Votación pública de dominios dudosos mediante issues de GitHub.

GitHub Pages es estático y no puede guardar votos, así que cada dominio pendiente tiene un
issue y se vota con 👍 / 👎. Cada cuenta cuenta una vez. El bot recuenta en cada ejecución:
  neto >= VOTE_THRESHOLD   -> aprobado (se publica aparte, como experimental)
  neto <= -VOTE_THRESHOLD  -> rechazado (no se vuelve a probar)
Un mantenedor puede decidir cerrando el issue: "completed" aprueba, "not planned" rechaza.
"""

import os
import re
from datetime import datetime, timedelta, timezone

import requests as http

from config.settings import MIN_VOTER_ACCOUNT_DAYS, VOTE_LABEL, VOTE_THRESHOLD, VOTES_WEB_URL

# Tope por ejecución: evita que alguien inunde el repo de issues mencionando dominios falsos
MAX_NEW_ISSUES = 5

_BODY = """\
> ⚠️ **Experimental.** Este dominio no está verificado, no promete estabilidad y está sujeto a \
votación para comprobar su legitimidad y utilidad.
> **Experimental.** This domain is unverified, comes with no promise of stability, and is subject \
to a vote on its legitimacy and usefulness.

**Dominio / Domain:** `{domain}`

### 🗳️ Votos reales / Real votes: 👍 {up} · 👎 {down}

Contados por el bot el {when}. / Counted by the bot on {when}.
[Ver recuento en vivo / See live count]({web})

### 👇 Vota con los botones 👍 y 👎 al final de este mensaje / Vote with the 👍 and 👎 buttons below

| Botón / Button | Significado / Meaning |
|---|---|
| 👍 | **A favor / In favour:** legítimo y útil / legitimate and useful |
| 👎 | **En contra / Against:** falso, peligroso o inútil / fake, dangerous or useless |

Los botones empiezan en 1 porque el bot los pulsa para que se vean; ese voto no cuenta. / \
The buttons start at 1 because the bot presses them to keep them visible; that vote does not count.

Se aprueba con {n} votos netos y se rechaza con -{n}. / Approved at {n} net votes, rejected at -{n}.
Solo cuentan cuentas con más de {days} días. / Only accounts older than {days} days count.

🛑 Si la página pide abrir PowerShell, CMD o la terminal y pegar un comando, **ciérrala y vota 👎**. \
No introduzcas contraseñas. / If the page asks you to paste a command into PowerShell, CMD or a \
terminal, **close it and vote 👎**. Never enter passwords.
"""


def issue_title(domain):
    return f"Votación de dominio / Domain vote: {domain}"


def issue_body(domain, up=0, down=0):
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return _BODY.format(domain=domain, n=VOTE_THRESHOLD, days=MIN_VOTER_ACCOUNT_DAYS,
                        up=up, down=down, when=when, web=VOTES_WEB_URL)


def _enabled():
    return bool(os.getenv("GITHUB_TOKEN") and os.getenv("GITHUB_REPOSITORY"))


def _api(method, path, **kw):
    r = http.request(
        method, f"https://api.github.com{path}", timeout=20,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json"}, **kw)
    r.raise_for_status()
    return r.json()


def _issues_path():
    return f"/repos/{os.environ['GITHUB_REPOSITORY']}/issues"


def _is_old_enough(login, cache):
    if login not in cache:
        created = datetime.fromisoformat(_api("get", f"/users/{login}")["created_at"].replace("Z", "+00:00"))
        cache[login] = datetime.now(timezone.utc) - created >= timedelta(days=MIN_VOTER_ACCOUNT_DAYS)
    return cache[login]


def _show_buttons(number, present=()):
    """El bot reacciona con 👍 y 👎: sin ninguna reacción, GitHub no enseña esos botones."""
    for content in ("+1", "-1"):
        if content not in present:
            _api("post", f"{_issues_path()}/{number}/reactions", json={"content": content})


def _read_votes(number, cache):
    """Devuelve (👍, 👎, reacciones del bot). Ignora bots, cuentas recientes y votos dobles."""
    choices, from_bot, page = {}, set(), 1
    while True:
        batch = _api("get", f"{_issues_path()}/{number}/reactions", params={"per_page": 100, "page": page})
        for reaction in batch:
            user = reaction.get("user") or {}
            # La API etiqueta a github-actions[bot] como "User": manda el sufijo del nombre,
            # que ninguna persona puede usar en GitHub
            if user.get("type") == "Bot" or user.get("login", "").endswith("[bot]"):
                from_bot.add(reaction["content"])
            elif user.get("type") == "User" and reaction["content"] in ("+1", "-1"):
                choices.setdefault(user["login"], set()).add(int(reaction["content"]))
        if len(batch) < 100:
            break
        page += 1
    valid = [next(iter(c)) for login, c in choices.items() if len(c) == 1 and _is_old_enough(login, cache)]
    return valid.count(1), valid.count(-1), from_bot


def sync_votes(voter):
    """Actualiza votes/verified/rejected de cada dominio con votación abierta."""
    if not _enabled():
        return
    cache = {}
    for domain, info in voter.domains.items():
        if not info.get("issue"):
            continue
        try:
            issue = _api("get", f"{_issues_path()}/{info['issue']}")
            up, down, from_bot = _read_votes(info["issue"], cache)
        except Exception as e:  # sin respuesta de GitHub se conserva la decisión anterior
            print(f"  [!] Votos de {domain}: {type(e).__name__}: {str(e)[:80]}")
            continue
        net = up - down
        if issue["state"] == "closed":
            approved = issue.get("state_reason") == "completed"
            rejected = not approved
        else:
            approved, rejected = net >= VOTE_THRESHOLD, net <= -VOTE_THRESHOLD
        info.update(votes=net, verified=approved, rejected=rejected)
        print(f"  [🗳️] {domain}: {net:+d} {'aprobado' if approved else 'rechazado' if rejected else 'pendiente'}")
        if issue["state"] == "open":
            try:
                _show_buttons(info["issue"], from_bot)
                _api("patch", f"{_issues_path()}/{info['issue']}", json={"body": issue_body(domain, up, down)})
            except Exception as e:  # es solo presentación: el recuento ya está hecho
                print(f"  [!] Botones de {domain}: {type(e).__name__}: {str(e)[:80]}")
    voter.save()


def open_vote_issues(voter):
    """Abre un issue por dominio pendiente que aún no tenga votación."""
    pending = [d for d in voter.get_pending()
               if voter.domains[d].get("proposed_by") == "needs-review"
               and not voter.domains[d].get("issue") and re.fullmatch(r"[a-z0-9.-]+", d)]
    if not _enabled() or not pending:
        return
    try:
        # Si una ejecución anterior creó el issue pero no guardó el número, se reutiliza
        existing = {i["title"]: i["number"] for i in _api(
            "get", _issues_path(), params={"labels": VOTE_LABEL, "state": "all", "per_page": 100})}
        created = 0
        for domain in pending:
            number = existing.get(issue_title(domain))
            if number is None:
                if created >= MAX_NEW_ISSUES:
                    continue
                number = _api("post", _issues_path(), json={
                    "title": issue_title(domain), "labels": [VOTE_LABEL],
                    "body": issue_body(domain),
                })["number"]
                created += 1
                print(f"  [🗳️] Votación abierta para {domain}: #{number}")
            voter.domains[domain]["issue"] = number
            _show_buttons(number)
    except Exception as e:
        print(f"  [!] No se pudieron abrir votaciones: {type(e).__name__}: {str(e)[:80]}")
    voter.save()
