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
| `media-server/` | Gluetun (VPN) + qBittorrent + Jackett + Prowlarr + FlareSolverr, Radarr + Sonarr + Bazarr + Seerr + Recyclarr + Maintainerr, Jellyfin |
| `pihole/` | Pi-hole + Unbound |
| `monitoring/` | Prometheus + Grafana + cAdvisor + Node Exporter + Alertmanager |
| `homepage/` | Homepage dashboard |
| `nextcloud/` | Nextcloud |
| `portainer/` | Portainer |
| `homeassistant/` | Home Assistant + Whisper (Canary) + Pocket TTS (voix locale), sur `traefik-network` et sur le réseau `flight-desk` de Hermes. Détail : section Home Assistant ci-dessous |
| `hermes-agent/` | Gone: the Hermes stack moved to the flight-desk project on 22 Nov 2026 (`~/Documents/flight-desk/hermes/`, container `flight-desk-hermes`, webhooks on `127.0.0.1:8645`, MCP client of the engine on `172.30.0.1:8652`). It serves Flight Desk only and sends the daily « Principe du matin »; the home-server assistant (Docker proxy, Scrutiny route, Pi-hole, Jellyfin) is retired, Scrutiny's notification removed |
| `music-assistant/` | Music Assistant (Spotify vers la Sonos et la télé), en réseau hôte. Détail : section Home Assistant ci-dessous |
| `ib-gateway/` | Gone: the two IB Gateway + IBC containers (`ib-gateway`, `ib-gateway-live`, loopback only) live in the flight-desk project since 14 Nov 2026, `~/Documents/flight-desk/gateway/` (`npm run gateway` there), same container names and ports; the engine restarts the live one when its daily restart hangs |

### Home Assistant

Home Assistant 2026.12 (image `stable`), Whisper et Pocket TTS dans `homeassistant/`, Music Assistant dans `music-assistant/`. Comptes :
`nosco` (admin) et `hermes` (utilisateur ordinaire, dont le jeton sert au serveur MCP). Adresse fixée à `https://homeassistant.hivian.net`
(interne et externe, `core.config`) : sans elle, les connexions par navigateur revenaient sur `homeassistant.local`, introuvable.
Joignable sur le réseau de la maison seulement (le nom est une réécriture de Pi-hole).

**Réseau.** Deux réseaux (`traefik-network`, `flight-desk`) : le label `traefik.docker.network=traefik-network` est obligatoire, sinon
Traefik vise l'adresse du mauvais réseau. Isolé dans Docker, Home Assistant ne découvre rien par mDNS : la télé, la Sonos et Music
Assistant sont donnés par leur adresse. Port 1400 publié pour les événements de la Sonos (`sonos:` de `configuration.yaml`, `advertise_addr`).

**Voix.** Assistant « Hermes » (préféré, `fr`) : Canary 1B v2 de NVIDIA (`nemo-canary-1b-v2` int8 par onnx-asr, dans l'image `wyoming-whisper`, conteneur `whisper`, Wyoming 10300 ;
français forcé, moins d'une seconde par commande, 2,4 Go au plus ; préféré le 15 déc. 2026, après le passage à 16 Go de RAM, à Whisper base et small
et à Parakeet v3, qui prend parfois un mot seul pour de l'anglais) → commandes locales d'abord
(`prefer_local_intents`) → sinon agent **LiteLLM** natif vers le profil vocal de Hermes (`http://flight-desk-hermes:8642/p/voice/v1`,
modèle `voice`, clé `HERMES_API_KEY` de `flight-desk/hermes/.env`) → Pocket TTS de Kyutai, voix Charles (voix anglaise du catalogue,
qui parle français ; conteneur `pocket-tts`, image `ghcr.io/araa47/wyoming_pocket_tts` épinglée en 1.4.11, modèle `french`, Wyoming 10200, `tts.pocket_tts` ; il se déclare
en `fr`, d'où `tts_language: fr` ; premier son en 0,2 s, deux fois plus vite que le temps réel ; `homeassistant/pocket_tts_streaming.py`
lui ajoute l'entrée en flux : Home Assistant lui passe la réponse au fil de l'eau et il dit chaque phrase dès qu'elle est complète, alors que
sans elle Home Assistant attendait toute la réponse puis tout le son avant de jouer quoi que ce soit ; le même script écrit les nombres en
toutes lettres (heures, ordinaux, décimales, %, °, €, km), que le modèle lit mal, et « Hermes » en « Hermès » (sans accent, il disait « Herme ») (vérification : `python3 pocket_tts_streaming.py test` ;
le fichier est monté seul, donc recréer le conteneur après l'avoir modifié, un simple redémarrage garde l'ancienne version) ; il a remplacé Piper le 15 déc. 2026, plus
naturel ; Supertonic 3 et OmniVoice, essayés, sont trop lents sur le N95 ; le clonage de voix demanderait un jeton Hugging Face). Whisper (Canary) et Pocket TTS sont aussi publiés sur la boucle locale (`127.0.0.1:10300`, `127.0.0.1:10200`) pour le moteur de Flight Desk, qui fait parler Hermes au desk (Cmd+E) avec la même chaîne et la même voix. Seul Hermes sort de la maison (Anthropic) ; Google Cloud, essayé le 6 déc. 2026, a été retiré pour la
confidentialité. Le moteur Flight Desk poste chaque analyse finie sur le webhook `flight-desk-analysis-…`, que l'automatisation
`flight_desk_analysis` fait lire au téléphone (`notify.mobile_app_home_assistant_mobile`, message `TTS`).

**Hermes et la maison.** Serveur MCP de Home Assistant (intégration `mcp_server`, API Assist seule, sans admin) sur
`http://homeassistant:8123/api/mcp`, pour le profil vocal de Hermes, avec le jeton de l'utilisateur `hermes`. Hermes ne voit que les
entités exposées à Assist : `light.ambiance`, `media_player.tele`, `media_player.sonos`, les scripts `ambiance`, `tele`,
`musique`, `sonos`, et la liste de courses.

**Hiérarchie.** Trois couches, un contrat par appareil : l'interpréteur local de Home Assistant (gabarits ou lexique) d'abord, Hermes ensuite pour tout le reste, et sous les deux les scripts `ambiance`, `tele`, `musique`, `sonos` à paramètres typés (listes fermées), publiés à Hermes en schéma JSON par le serveur MCP : ni les scripts ni Hermes ne se passent de phrases à décortiquer.

**Noms dits à la voix.** Champ `aliases_v2` du registre des entités (Home Assistant 2026 ne lit plus `aliases` ; `None` y vaut le nom
calculé) ; `customize` de `configuration.yaml` ne change que l'affichage. Juste après un redémarrage, le ruban Bluetooth est
indisponible un moment : un test vocal dit alors « je ne connais pas cet appareil ».

**Phrases locales.** Les déclencheurs de phrase des automatisations passent **avant** les commandes intégrées, et tous ceux qui
correspondent s'exécutent : jamais de phrase générique du type « mets {x} », qui volerait « mets la lumière à 30 % ». Un mot seul suffit, sans passer par Hermes : « lumière », « télé » (bascule), un nom d'appli, « musique », une couleur ou une ambiance du ruban (sauf « lecture », ambigu), « pause », « stop », « suivant », « retour », « accueil », « silence ». Automatisations :
`lumiere_ambiance` (« lumière » bascule le ruban), `ambiance_voix` (un lexique repère couleurs, familles, ambiances, « hasard »,
« défilement », « musique » et remplit le contrat d'`ambiance`), `tele_voix` (un déclencheur par action, un lexique des noms d'applis), `musique_voix` (un déclencheur par type, trois règles communes :
« sur la télé », « en aléatoire / au hasard », « ma / mes » ; « mets du bleu » reste une couleur), `musique_controle` (suivant, précédent, pause, reprise,
« c'est quoi ce morceau ? » ; la musique si la file de Music Assistant joue, sinon la télé).

**Ruban LED « Ambiance ».** Contrôleur Bluetooth SP611E (BanlanX ; une seule connexion à la fois, l'appli doit être fermée) par
l'extension UniLED 2.2.6 (`custom_components/uniled`, installée depuis l'archive GitHub, sans HACS), **corrigée localement** deux fois :
`ATTR_COLOR_TEMP` (retiré de Home Assistant en 2026.1) remplacé par une constante locale, et `color_mode` ramené à un mode que Home
Assistant accepte sous un effet. À refaire après toute réinstallation. Bluetooth par `/run/dbus` sous le profil AppArmor
`docker-homeassistant` (`homeassistant/apparmor-docker-homeassistant` : docker-default, qui refuse tout D-Bus, plus BlueZ seul),
installé dans `/etc/apparmor.d` et chargé par `sudo apparmor_parser -r -W` ; sans lui chargé, le conteneur ne démarre pas. Le contrôleur Bluetooth (Realtek RTL8821C, USB) se bloque parfois : le noyau
le réinitialise et il revient sous un autre nom (`hci0` → `hci1`, même adresse), que Home Assistant ne suit pas (« adapter 'hci0' not
found » en boucle, ruban `unavailable`) ; UniLED, lui, ne se reconnecte jamais seul après une erreur GATT. Dans les deux cas un
redémarrage de Home Assistant le ramène en 20 s : l'automatisation `ruban_relance` le fait après 10 min d'indisponibilité, seulement
depuis on/off (pas de boucle : un ruban encore injoignable après le redémarrage reste indisponible, il faut alors le débrancher). Script
`ambiance`, **contrat à paramètres explicites** sans aucune interprétation du français (des tables seulement) : `mode` (couleur, effet,
ambiance, hasard, defilement), `couleur` (palette réglée pour le ruban : l'orange d'écran 255,165,0 y sort jaune, d'où 255,60,0 ; une
couleur arrête l'effet en cours, sinon elle ne fait que le teinter), `couleurs` et `effet` (famille : vague, feu, comète… vers les 161
effets anglais ; les couleurs demandées d'abord), `ambiance` (boîte de nuit, fête, cheminée, noël, zen, océan, romantique, cinéma,
lecture), `musique`, `luminosite`, `vitesse`, `longueur`. `show_ambiance` joue boîte de nuit et fête en spectacle (un effet vif tiré
toutes les 15 à 45 s, tant que le ruban est allumé et au plus 4 h ; le script `ambiance` l'arrête à chaque appel).

**Télé et son.** Google TV Streamer (`192.168.0.139`) par Android TV Remote (`media_player.tele`, appairée par code) ; son appareil
Google Cast (`media_player.salon`) est désactivé, doublon d'Android TV Remote ; la télé suit par HDMI-CEC. Le boîtier refuse le lancement par identifiant
(`market://launch?id=…`, « Received an error from the device » dans le journal). Script `tele`, **contrat** : `action` (appli,
allumer, eteindre, pause, lecture, accueil, retour) et `appli` (liste fermée) ; une table appli → lien profond (YouTube
`https://www.youtube.com`, Netflix `netflix://`, Prime `https://app.primevideo.com`, Disney+ `https://www.disneyplus.com`, Spotify
`spotify://`, Plex `plex://`, Twitch `twitch://home` ; Jellyfin, Canal+, France TV, Arte sans lien connu, refusés), le réveil du
boîtier en veille, et la vérification de l'`app_id` affiché ; accueil et retour par `remote.tele` (touches HOME, BACK). Sonos Beam (`192.168.0.77`, `media_player.sonos`, `switch.mode_nuit`, `switch.dialogues`, ces deux-là hors
Assist) : script `sonos`, **contrat** `action` (volume avec `niveau` 0 à 100, plus_fort et moins_fort avec `pas`, muet, son, mode_nuit
et dialogues avec `actif`, tele pour revenir à l'entrée TV) ; automatisation `sonos_voix`, un déclencheur par action (le volume
n'est plus dans les commandes de la musique : deux déclencheurs qui correspondent s'exécutent tous les deux).

**Musique.** Music Assistant 2.10 en réseau hôte (les lecteurs le trouvent par mDNS et lisent son flux sur le mini-PC : interface et API
8095, flux 8097), relié à Home Assistant par l'intégration Music Assistant (connexion par le navigateur). Spotify Premium (compte
« JeRoll », lecture par librespot autorisée depuis l'appli Spotify). Sans identifiant développeur à lui, Spotify le freine (« Rate
Limiter » dans son journal, lecture annulée après 60 s) : Paramètres › Spotify › use developer key, redirect
`https://music-assistant.io/callback`. Lecteurs : `media_player.musique_sonos`, `media_player.musique_tele` (hors Assist) ; ses autres lecteurs
(écran de la télé, Mac « Nosco », Xbox) sont désactivés dans Home Assistant, pas dans Music Assistant. Home Assistant 2026 fait un
appareil par intégration, jamais fusionnés : la télé y est « Télé » et « Musique (télé) », la Beam « Sonos » et « Musique (Sonos) »
(noms donnés dans Home Assistant : les appareils s'appellent tous « Salon » d'eux-mêmes). Tableau de bord : une carte par
chose qu'on touche (Télé, Musique (Sonos), Ambiance) ; doublons et technique masqués (`hidden_by: user` : `media_player.sonos`,
`remote.tele`, `media_player.musique_tele`, réglages du ruban, scripts, automatisations), toujours actifs et exposés : l'exposition
explicite à Assist prime sur le masquage. Thèmes (choix dans le profil) dans `/config/themes`, sans HACS : Catppuccin, Mushroom,
Google, iOS (4 variantes, fonds dans `/config/www/ios-themes`, liens CDN réécrits en `/local`). Moteur de lecture Spotify **Soloist** (officiel ; librespot,
le premier choix, se voyait refuser les clés audio : « error audio key ») ; un premier morceau met parfois 20 à 30 s à démarrer. Script
`musique` à **paramètres explicites**, sans aucune interprétation du français : `quoi`, `type` (playlist, genre, artiste, morceau + `artiste`,
album, mix, auto), `source` (spotify par défaut, bibliotheque quand le trader dit « ma / mes »), `aleatoire`, `lieu` (sonos, tele).
Playlists et genres se cherchent sur Spotify hors de la bibliothèque, sauf `source: bibliotheque`. La lecture part à part
(`script.musique_lecture`, mélange appliqué après coup : Music Assistant le refuse sur une file radio) : la voix répond en 20 s au plus,
« c'est parti » sur un nouveau titre de la file de Music Assistant, sinon « Je lance… » ; si rien ne vient, la Sonos est rendue à l'entrée TV.

**Outils de diagnostic.** Le jeton de l'utilisateur `hermes` permet `/api/states`, `/api/services/…` (`?return_response` pour un script)
et `/api/conversation/process` (tester une phrase avec `agent_id: conversation.home_assistant`, `language: fr`), pas les points admin.
Ce qui s'est exécuté est dans la base du recorder (`home-assistant_v2.db`, tables `events`, `event_types`, `event_data`) ; ce que
Whisper a entendu, dans `docker logs whisper`. Éditer `.storage`, `scripts.yaml` ou `automations.yaml` conteneur arrêté.

**Sauvegarde.** Chaque nuit à 4 h 30 (cron de `crypthug`), `~/Documents/scripts/sync.sh` copie les YAML, les thèmes et
l'UniLED corrigé (et la configuration de Homepage et d'Unbound) dans le dépôt privé `hivian/scripts`, commite s'ils ont changé et
pousse (journal : `~/.local/state/ha-sync.log`).
`.storage` (registres, jetons) et `secrets.yaml` restent dehors, couverts par les sauvegardes de Home Assistant (réglages recommandés :
une par jour vers 4 h 45, trois gardées dans `/config/backups`, chiffrées, clé dans le kit d'urgence de l'utilisateur). À 6 h,
`homeassistant/backup.sh` (même dépôt) les copie sur Proton Drive par `rclone` (`proton:Backups/homeassistant`, 30 jours gardés ; journal :
`~/.local/state/ha-backup.log`).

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

### Media automation
Seerr (requests) → Radarr (movies) and Sonarr (series) → Prowlarr (indexers, behind the VPN in Gluetun's namespace: the others reach it at `http://gluetun:9696`, it reaches FlareSolverr at `http://localhost:8191` and the apps by their container name) → qBittorrent (`gluetun:8082`, categories `radarr` and `sonarr`) → Jellyfin, refreshed by a Radarr/Sonarr connection; Bazarr adds subtitles (French, then English). Radarr, Sonarr and Bazarr mount the whole media folder as `/downloads`, the path qBittorrent sees it by: an import is a hardlink, so a file still seeding takes its space once. Libraries: `/downloads/movies`, `/downloads/tv`.

Seeding rules live on each Prowlarr indexer and follow it into Radarr and Sonarr, which remove a torrent once qBittorrent has stopped it: TorrentLeech 14 days or ratio 2 (last resort: priority 50, two grabs a day; 10 days is its longest minimum, 0.4 its lowest account ratio), public sites a day or ratio 1 (also qBittorrent's global limit). TorrentLeech's login came from Jackett (its API hands the password back in clear; the JSON file keeps it encrypted). Recyclarr syncs the TRaSH Guides profiles daily (« HD Bluray + WEB », « WEB-1080p »; its files, with the API keys, in the `recyclarr/configs` volume). Jackett stays for qBittorrent's own search tab only.

The end of a seed frees nothing (the library keeps its hardlink): Maintainerr (Jellyfin, Radarr, Sonarr and Seerr connected, telemetry off) removes media by the rules set in its interface, none by default.

### gitignore Strategy
`.gitignore` uses an allowlist approach: ignores everything in subdirectories by default, then explicitly un-ignores `docker-compose.yml` and `.env.template`. This means new files added to stack directories (data, configs, secrets) are automatically excluded.
