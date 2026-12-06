# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A self-hosted Docker home server setup using Traefik as a reverse proxy with automatic HTTPS via Let's Encrypt (Cloudflare DNS challenge). Services are organized into independent stacks, each in its own subdirectory.

## Common Commands

**One-time network setup (required before first run):**
```bash
docker network create traefik-network
```

**Start/stop service groups (uses root `.env` to resolve `ACTIVE_SERVICES`):**
```bash
./docker-compose.sh ACTIVE_SERVICES up -d
./docker-compose.sh ACTIVE_SERVICES down
```

**Operate on a single service stack directly** (root `.env` must be exported first, otherwise `VOLUMES_ROOT_PATH`, `PUID`, etc. are empty and containers start on blank configs under `/<stack>/config`):
```bash
export $(cat .env | sed 's/#.*//g' | xargs)
cd traefik && docker compose up -d
cd media-server && docker compose down
docker compose -f media-server/docker-compose.yml logs -f
```

**Restart specific service groups (uses `RESTART_SERVICES` from `.env`):**
```bash
./docker-compose.sh RESTART_SERVICES restart
```

**Test VPN/Gluetun connectivity:**
```bash
docker run --rm --network=container:gluetun alpine:3.18 sh -c "apk add wget && wget -qO- https://ipinfo.io"
```

**Fix Grafana volume permissions if needed:**
```bash
chown 472:root ./monitoring/data/.
```

## Architecture

### Réseau du mini-PC
L'IPv6 du mini-PC est mort (6 déc. 2026) : Docker Hub et Anthropic injoignables en v6, parfaits en v4, et le démon Docker tente le v6 d'abord
(un `docker pull` échoue sur un certificat d'un autre site). `/etc/gai.conf` préfère déjà l'IPv4 mais le démon ne le lit pas : couper l'IPv6
(`/etc/sysctl.d/99-ipv6-off.conf`, `net.ipv6.conf.all.disable_ipv6=1`) ou corriger le routage côté box.


### Network Model
All services share a single external Docker bridge network (`traefik-network`, subnet `172.18.0.0/16`). Traefik listens on this network and routes HTTPS traffic based on hostname. Services are registered with Traefik via Docker labels — no static config files needed.

Pihole and Unbound have fixed IPs on the subnet (`172.18.0.20` and `172.18.0.21`) for DNS chaining: Pi-hole forwards to Unbound for recursive resolution.

### Service Stacks
Each subdirectory is an independent stack:

| Directory | Services |
|-----------|----------|
| `traefik/` | Traefik reverse proxy + whoami |
| `media-server/` | Gluetun (VPN) + qBittorrent + Jackett + Jellyfin |
| `pihole/` | Pi-hole + Unbound |
| `monitoring/` | Prometheus + Grafana + cAdvisor + Node Exporter + Alertmanager |
| `homepage/` | Homepage dashboard |
| `nextcloud/` | Nextcloud |
| `portainer/` | Portainer |
| `homeassistant/` | Home Assistant (2026.12, image `stable`, mise à jour le 6 déc. 2026) + Whisper (voix → texte, Wyoming 10300, `base-int8` fr) + Piper (texte → voix, Wyoming 10200, voix `fr_FR-upmc-medium`), sur `traefik-network` (label `traefik.docker.network` obligatoire : deux réseaux) et sur le réseau `flight-desk` de Hermes. Chaîne vocale : l'application Android (Assist) → Whisper → agent de conversation **LiteLLM** (intégration native, URL `http://flight-desk-hermes:8642/p/voice/v1`, modèle `voice`, clé `HERMES_API_KEY` de `flight-desk/hermes/.env`) → Piper ; assistant « Hermes » (fr, préféré ; Piper attend `tts_language: fr_FR`). Tout reste sur le mini-PC sauf Hermes (Anthropic) : Google Cloud (voix Chirp 3 HD « Puck ») essayé le 6 déc. 2026 puis abandonné pour la confidentialité ; son intégration et sa clé retirées de Home Assistant le même jour. Retour : le moteur Flight Desk poste chaque analyse sur le webhook `flight-desk-analysis-…` et l'automatisation « Lire une analyse de Flight Desk » la fait lire au téléphone (`notify.mobile_app_home_assistant_mobile`, message `TTS`). Bluetooth : `/run/dbus` monté et profil AppArmor `docker-homeassistant` (`homeassistant/apparmor-docker-homeassistant` = docker-default + D-Bus vers BlueZ seul ; docker-default refuse tout D-Bus), installé dans `/etc/apparmor.d` et chargé avec `sudo apparmor_parser -r -W` ; sans lui chargé, le conteneur ne démarre pas. Seule extension tierce : UniLED 2.2.6 (`custom_components/uniled`, installée depuis l'archive GitHub, sans HACS) pour le ruban LED Bluetooth « SP611E » (BanlanX ; une seule connexion à la fois avec l'appli), **corrigée localement** : `light.py` importait `ATTR_COLOR_TEMP`, retiré de Home Assistant en 2026.1, remplacé par une constante locale `"color_temp"`, et `color_mode` ramené à un mode que Home Assistant accepte sous un effet (sinon « unsupported color mode rgb when rendering an effect ») ; deux corrections à refaire après toute réinstallation. Couleurs et effets par deux scripts exposés à Assist (donc outils de Hermes par le MCP) : `script.couleur_ambiance` (palette réglée pour le ruban : l'orange d'écran 255,165,0 y sort jaune, d'où 255,60,0 ; comprend « fixe », « non animé », « du » ; arrête l'effet en cours, sinon la couleur ne fait que teinter l'effet) et `script.effet_ambiance` (mots français vers les 161 effets anglais, « au hasard » tire effet, vitesse et longueur en préférant les couleurs demandées, « défilement », « musique ») ; ambiances nommées dans `effet_ambiance` (boîte de nuit et fête tirent parmi plusieurs effets vifs, cheminée, noël, zen, océan, romantique, cinéma, lecture ; « en musique » pour leur version sonore ; boîte de nuit et fête jouent en spectacle : `script.show_ambiance` tire un effet, sa vitesse et sa longueur toutes les 15 à 45 s, tant que le ruban est allumé et au plus 4 h, arrêté par toute autre couleur ou effet) ; automatisation `ambiance_couleur_effet` pour les phrases locales (« mets le ruban en orange », « effet vague bleue », « surprends-moi »). Entité `light.ambiance` (« Ambiance », alias Ruban, LED) ; l'assistant « Hermes » traite d'abord les commandes de la maison en local (`prefer_local_intents`), le reste va à Hermes. Commande locale « lumière » (automatisation `lumiere_ambiance`, déclencheur de conversation) : bascule le ruban. Serveur MCP de Home Assistant (intégration `mcp_server`, API Assist seule, sans exiger d'admin) sur `http://homeassistant:8123/api/mcp`, pour le profil vocal de Hermes avec le jeton d'un utilisateur non administrateur (`HOMEASSISTANT_TOKEN` de `flight-desk/hermes/.env`). Télé du salon : Google TV Streamer (`192.168.0.139`) par **Android TV Remote** (`media_player.tele`, « Télé », appairée par code) et **Google Cast** (`media_player.salon`, état seulement, hors Assist) ; la télé suit le boîtier par HDMI-CEC. Barre de son **Sonos Beam** (`192.168.0.77`, `media_player.sonos`, « Sonos » ; `switch.mode_nuit`, `switch.dialogues`) déclarée dans `configuration.yaml` (`sonos: media_player: hosts`, `advertise_addr: 192.168.0.11`) avec le port 1400 publié pour ses événements. Applis par `script.appli_tele` et l'automatisation `tele_appli` (« mets YouTube ») : le boîtier refuse le lancement par identifiant (`market://launch?id=…`, « Received an error from the device » dans le journal), seuls les liens profonds ouvrent une appli (YouTube `https://www.youtube.com`, Netflix `netflix://`, Prime `https://app.primevideo.com`, Disney+ `https://www.disneyplus.com`, Spotify `spotify://`, Plex `plex://`, Twitch `twitch://home`) ; Jellyfin, Canal+, France TV, Arte sans lien connu. Le script vérifie l'`app_id` de la télé et dit si l'appli est vraiment ouverte. Noms dits à la voix : champ `aliases_v2` du registre des entités (Home Assistant 2026 ne lit plus `aliases`) ; `customize` ne change que l'affichage. Adresse de Home Assistant fixée à `https://homeassistant.hivian.net` (interne et externe, `core.config`) : sans elle, les connexions par navigateur (Music Assistant) revenaient sur `homeassistant.local`, introuvable. Plusieurs déclencheurs de phrase qui correspondent s'exécutent tous, et passent avant les commandes intégrées : jamais de phrase générique du type « mets {x} ». Comptes : `nosco` (admin) et `hermes` (simple utilisateur, jeton du MCP) |
| `hermes-agent/` | Gone: the Hermes stack moved to the flight-desk project on 22 Nov 2026 (`~/Documents/flight-desk/hermes/`, container `flight-desk-hermes`, webhooks on `127.0.0.1:8645`, MCP client of the engine on `172.30.0.1:8652`). It serves Flight Desk only and sends the daily « Principe du matin »; the home-server assistant (Docker proxy, Scrutiny route, Pi-hole, Jellyfin) is retired, Scrutiny's notification removed |
| `music-assistant/` | Music Assistant 2.10 (`ghcr.io/music-assistant/server:stable`), en réseau hôte (les lecteurs le trouvent par mDNS et lisent son flux sur le mini-PC : interface et API 8095, flux 8097). Spotify (Premium, compte « JeRoll », lecture par librespot, autorisée depuis l'appli Spotify ; Spotify le freine — « Rate Limiter » — tant qu'il n'a pas d'identifiant développeur à lui : Paramètres › Spotify › use developer key, redirect `https://music-assistant.io/callback`). Lecteurs vus seuls : Sonos Beam, Google TV (Cast), la télé (AirPlay, DLNA). Relié à Home Assistant par l'intégration Music Assistant (connexion par le navigateur) : lecteurs `media_player.musique_sonos`, `media_player.musique_tele` (hors Assist), `script.musique` (playlists de la bibliothèque d'abord, artiste en mode radio, morceau « X de Y », album, genres, « sur la télé ») et les automatisations `musique_voix`, `musique_controle` (suivant, pause, volume, « c'est quoi ce morceau ») qui ne visent la musique que si la file de Music Assistant joue (la Sonos « joue » aussi l'entrée TV) |
| `ib-gateway/` | Gone: the two IB Gateway + IBC containers (`ib-gateway`, `ib-gateway-live`, loopback only) live in the flight-desk project since 14 Nov 2026, `~/Documents/flight-desk/gateway/` (`npm run gateway` there), same container names and ports; the engine restarts the live one when its daily restart hangs |

### Environment Variable Layering
- Root `.env` defines global vars: `PUID`, `PGID`, `TZ`, `VOLUMES_ROOT_PATH`, `SERVER_DOMAIN`, `SERVER_IP`, `URL_SCHEME`, `ACTIVE_SERVICES`, `RESTART_SERVICES`
- Each stack's `.env` inherits globals and adds stack-specific vars (e.g., `VOLUME_PATH=${VOLUMES_ROOT_PATH}/media-server`, subdomain names, API keys)
- `.env.template` files are committed; `.env` files with real values are gitignored

### Traefik Integration Pattern
Services expose themselves to Traefik and Homepage exclusively via Docker labels:
```yaml
labels:
  - traefik.enable=true
  - traefik.http.routers.<name>.rule=Host(`${SUB_DOMAIN}.${SERVER_DOMAIN}`)
  - traefik.http.routers.<name>.entrypoints=websecure
  - traefik.http.services.<name>.loadbalancer.server.port=<port>
  - homepage.group=<Group>
  - homepage.name=<Name>
  - homepage.href=${URL_SCHEME}://${SUB_DOMAIN}.${SERVER_DOMAIN}
  - homepage.widget.type=<type>
  - homepage.widget.url=${URL_SCHEME}://${SUB_DOMAIN}.${SERVER_DOMAIN}
```

### VPN Routing
qBittorrent and Jackett route all traffic through the Gluetun container using `network_mode: service:gluetun`. Traefik routes to them via Gluetun's network (labels on the Gluetun container, not the apps). Since they share Gluetun's namespace, qBittorrent reaches Jackett at `http://localhost:9117`.

qBittorrent's Search tab is wired to Jackett with the official `jackett.py` search plugin (Search > Search plugins > Install new > Web link), configured via `/config/qBittorrent/nova3/engines/jackett.json` (`url` = `http://localhost:9117`, `api_key` = Jackett API key).

### gitignore Strategy
`.gitignore` uses an allowlist approach: ignores everything in subdirectories by default, then explicitly un-ignores `docker-compose.yml` and `.env.template`. This means new files added to stack directories (data, configs, secrets) are automatically excluded.
