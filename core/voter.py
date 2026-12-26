"""
Módulo para la votación colaborativa de dominios.
"""

import json
import os
from datetime import datetime
from config.settings import DOMAINS_FILE

class Voter:
    """
    Guarda los dominios candidatos y su estado. Los votos se cuentan en community_votes.py.
    """

    def __init__(self):
        self.domains = self._load_json(DOMAINS_FILE)
    
    def _load_json(self, filepath):
        """Carga un archivo JSON o devuelve estructura vacía."""
        if os.path.exists(filepath):
            with open(filepath, "r") as f:
                return json.load(f)
        return {}
    
    def _save_json(self, filepath, data):
        """Guarda datos en un archivo JSON."""
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w") as f:
            json.dump(data, f, indent=2)
    
    def propose(self, domain, proposed_by="anonymous"):
        """Propone un nuevo dominio."""
        if domain not in self.domains:
            self.domains[domain] = {
                "proposed_by": proposed_by,
                "timestamp": datetime.now().isoformat(),
                "votes": 0,
                "verified": False
            }
            self._save_json(DOMAINS_FILE, self.domains)
            print(f"[+] Propuesto: {domain}")
        else:
            print(f"[*] Ya existe: {domain}")
    
    def send_to_review(self, domain):
        """Marca un dominio dudoso para que lo decida la votación en GitHub."""
        if domain not in self.domains:
            self.propose(domain, proposed_by="needs-review")
        elif self.domains[domain].get("proposed_by") != "needs-review":
            self.domains[domain]["proposed_by"] = "needs-review"
            self.save()

    def save(self):
        self._save_json(DOMAINS_FILE, self.domains)

    def get_pending(self):
        """Devuelve dominios sin decidir (ni aprobados ni rechazados)."""
        return [d for d, info in self.domains.items()
                if not info.get("verified") and not info.get("rejected")]

    def get_rejected(self):
        """Devuelve dominios rechazados por votación."""
        return [d for d, info in self.domains.items() if info.get("rejected")]
    
    def get_verified(self):
        """Devuelve dominios ya verificados."""
        return [d for d, info in self.domains.items() if info.get("verified", False)]
