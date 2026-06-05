# StaticHost

Self-hosted Plattform um HTML/JS-Apps per KI-Chat zu erstellen und zu veröffentlichen.

## Architektur

```
Open WebUI (Tool)
    │  HTTP + user_id  (nur intern)
    ▼
FastAPI :8000          ← Haupt-API, kein öffentlicher Port
FastAPI :9000          ← Caddy-Auth-Helper
    │
    ├── SQLite  /data/db/apps.db
    └── Volume  /data/apps/
                    │
                    └── Caddy :80/:443  (öffentlich)
                            apps.deine-domain.de/app-name/
```

## Setup

### 1. Verzeichnis vorbereiten

```bash
git clone <dieses-repo> statichost
cd statichost

# Datendirectory anlegen
mkdir -p ~/statichost-data

# .env anlegen
cp .env.example .env
```

### 2. .env anpassen

```bash
# Sicheres Token generieren
openssl rand -hex 32

# In .env eintragen:
INTERNAL_TOKEN=<generiertes-token>
APPS_DATA_PATH=/home/dein-user/statichost-data
```

### 3. Caddyfile anpassen

In `caddy/Caddyfile` die Domain ersetzen:
```
apps.deine-domain.de  →  apps.deineechte-domain.de
```

### 4. Starten

```bash
docker compose up -d

# Logs prüfen
docker compose logs -f
```

### 5. Open WebUI Tool einrichten

1. Open WebUI → **Einstellungen** → **Tools** → **Neues Tool**
2. Inhalt von `openwebui_tool.py` einfügen
3. Umgebungsvariablen setzen:
   - `STATICHOST_URL` = `http://statichost-api:8000`
   - `STATICHOST_TOKEN` = (dein INTERNAL_TOKEN)
   - `PUBLIC_BASE_URL` = `https://apps.deine-domain.de`

> **Wichtig:** Open WebUI muss im selben Docker-Netzwerk `internal` laufen,
> oder du verbindest es nachträglich:
> ```bash
> docker network connect statichost_internal open-webui
> ```

### 6. System-Prompt einrichten

Inhalt von `system_prompt.md` als System-Prompt für das gewünschte Modell
in Open WebUI eintragen.

## API-Referenz

Alle Routen benötigen den Header `X-Internal-Token: <dein-token>`.

| Method | Route | Beschreibung |
|--------|-------|-------------|
| POST | `/apps` | Neue App erstellen |
| GET | `/apps?owner_id=X` | Eigene Apps auflisten |
| GET | `/apps/{id}/code?owner_id=X` | HTML-Code laden |
| PUT | `/apps/{id}` | App aktualisieren |
| DELETE | `/apps/{id}?owner_id=X` | App löschen |
| GET | `/admin/apps` | Alle Apps (Admin) |
| PUT | `/admin/apps/{id}/status` | Online/Offline schalten |
| DELETE | `/admin/apps/{id}` | App force-löschen (Admin) |

## App offline schalten (Admin)

```bash
curl -X PUT http://localhost:8000/admin/apps/meine-app/status \
  -H "X-Internal-Token: <token>" \
  -H "Content-Type: application/json" \
  -d '{"online": false}'
```

## Backup

```bash
# Alles was wichtig ist liegt in ~/statichost-data
tar czf backup-$(date +%Y%m%d).tar.gz ~/statichost-data
```
