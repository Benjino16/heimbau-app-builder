"""
StaticHost Tool für Open WebUI
──────────────────────────────
Ermöglicht es Familienmitgliedern, per Chat HTML/JS-Apps zu erstellen,
zu bearbeiten und zu veröffentlichen.

Installation in Open WebUI:
  Einstellungen → Tools → Neues Tool → diesen Code einfügen
  Dann unter "Umgebungsvariablen" setzen:
    STATICHOST_URL   = http://statichost-api:8000
    STATICHOST_TOKEN = (dein INTERNAL_TOKEN aus .env)
"""

import os
import json
import urllib.request
import urllib.error
from typing import Optional

# ── Konfiguration ─────────────────────────────────────────────────────────────
STATICHOST_URL   = os.getenv("STATICHOST_URL",   "http://statichost-api:8000")
STATICHOST_TOKEN = os.getenv("STATICHOST_TOKEN", "change-me")
PUBLIC_BASE_URL  = os.getenv("PUBLIC_BASE_URL",  "https://apps.deine-domain.de")


def _request(method: str, path: str, body: Optional[dict] = None, params: Optional[dict] = None) -> dict:
    """Simple HTTP helper – kein requests-Modul nötig."""
    url = f"{STATICHOST_URL}{path}"
    if params:
        query = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in params.items())
        url = f"{url}?{query}"

    data = json.dumps(body).encode() if body else None
    req  = urllib.request.Request(url, data=data, method=method)
    req.add_header("X-Internal-Token", STATICHOST_TOKEN)
    req.add_header("Content-Type", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        raise Exception(f"API-Fehler {e.code}: {error_body}")


import urllib.parse  # noqa: E402 (needed by _request above)


# ── Tool-Klasse ───────────────────────────────────────────────────────────────
class Tools:
    def __init__(self):
        pass

    def create_app(
        self,
        name: str,
        html: str,
        __user__: dict = {},
    ) -> str:
        """
        Erstellt eine neue statische Web-App und veröffentlicht sie.

        :param name: Anzeigename der App (wird zur URL, z.B. "Mein Kalender" → /mein-kalender/)
        :param html: Vollständiger HTML-Code der App (inkl. eingebettetem CSS & JS)
        :param __user__: Wird von Open WebUI automatisch befüllt – nicht angeben!
        :return: Bestätigung mit der öffentlichen URL
        """
        owner_id    = __user__.get("id", "unknown")
        owner_email = __user__.get("email", "unknown")

        if not html.strip().startswith("<"):
            return "Fehler: html muss gültiges HTML sein (beginnend mit <)."

        result = _request("POST", "/apps", body={
            "name":        name,
            "html":        html,
            "owner_id":    owner_id,
            "owner_email": owner_email,
        })

        public_url = f"{PUBLIC_BASE_URL}{result['url']}"
        return (
            f"✅ App '{name}' wurde veröffentlicht!\n"
            f"🔗 URL: {public_url}\n"
            f"📝 ID:  {result['id']}\n\n"
            f"Tipp: Notiere dir die ID – du brauchst sie zum Bearbeiten."
        )

    def update_app(
        self,
        app_id: str,
        html: str,
        __user__: dict = {},
    ) -> str:
        """
        Aktualisiert eine bestehende App mit neuem HTML-Code.
        Kann auch aufgerufen werden wenn der Chat-Verlauf nicht mehr vorhanden ist.

        :param app_id: Die ID der App (z.B. "mein-kalender" oder "mein-kalender-a1b2c3")
        :param html: Neuer vollständiger HTML-Code
        :param __user__: Wird von Open WebUI automatisch befüllt – nicht angeben!
        """
        owner_id = __user__.get("id", "unknown")

        _request("PUT", f"/apps/{app_id}", body={
            "html":     html,
            "owner_id": owner_id,
        })

        public_url = f"{PUBLIC_BASE_URL}/{app_id}/"
        return (
            f"✅ App '{app_id}' wurde aktualisiert!\n"
            f"🔗 URL: {public_url}\n"
            f"💡 Tipp: Einmal im Browser neu laden (Strg+Shift+R) um den Cache zu leeren."
        )

    def get_app_code(
        self,
        app_id: str,
        __user__: dict = {},
    ) -> str:
        """
        Lädt den aktuellen HTML-Code einer App – zum Bearbeiten oder Anschauen.
        Nützlich wenn der ursprüngliche Chat-Verlauf nicht mehr vorhanden ist.

        :param app_id: Die ID der App
        :param __user__: Wird von Open WebUI automatisch befüllt – nicht angeben!
        """
        owner_id = __user__.get("id", "unknown")

        result = _request("GET", f"/apps/{app_id}/code", params={"owner_id": owner_id})

        return (
            f"📄 App: {result['name']} (ID: {result['id']})\n\n"
            f"```html\n{result['html']}\n```"
        )

    def list_my_apps(
        self,
        __user__: dict = {},
    ) -> str:
        """
        Listet alle Apps die der aktuelle Nutzer erstellt hat.

        :param __user__: Wird von Open WebUI automatisch befüllt – nicht angeben!
        """
        owner_id = __user__.get("id", "unknown")

        apps = _request("GET", "/apps", params={"owner_id": owner_id})

        if not apps:
            return "Du hast noch keine Apps erstellt."

        lines = ["📱 Deine Apps:\n"]
        for a in apps:
            status = "🟢 online" if a["online"] else "🔴 offline"
            lines.append(
                f"• {a['name']} ({status})\n"
                f"  ID: {a['id']}\n"
                f"  URL: {PUBLIC_BASE_URL}/{a['id']}/\n"
                f"  Erstellt: {a['created_at'][:10]}"
            )
        return "\n".join(lines)

    def delete_app(
        self,
        app_id: str,
        __user__: dict = {},
    ) -> str:
        """
        Löscht eine eigene App dauerhaft.

        :param app_id: Die ID der App
        :param __user__: Wird von Open WebUI automatisch befüllt – nicht angeben!
        """
        owner_id = __user__.get("id", "unknown")

        _request("DELETE", f"/apps/{app_id}", params={"owner_id": owner_id})
        return f"🗑️ App '{app_id}' wurde gelöscht."
