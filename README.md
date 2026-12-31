# Docker Home Server

A self-hosted homeserver setup.

Even though being only used on your local network it uses ```https``` via a wildcard certificate for every service. You can still access from all around the world via a VPN e.g. Wireguard. Traefik is the reverse proxy for all the services.

![Homepage](https://raw.githubusercontent.com/hivian/docker-home/master/dashboard.png)

## Prerequisites

- Server running docker
- [Cloudflare](https://www.cloudflare.com/) Domain
- DNS A-record pointing to your main server ip (e.g. 192.168.1.2)
- Wildcard CNAME record for your services, pointing to your A-record domain
- Docker compose files make use of environment variables. ```mv .env.template .env``` in root folder and subfolders, then update variables accordingly

## Initial Setup

1. Free port 53 for Pi-hole. Ubuntu and Fedora hold it with ```systemd-resolved``` ([Pi-hole's documentation](https://docs.pi-hole.net/docker/tips-and-tricks/#disable-systemd-resolved-port-53)):
   ```
   sudo sh -c 'mkdir -p /etc/systemd/resolved.conf.d && printf "[Resolve]\nDNSStubListener=no\n" > /etc/systemd/resolved.conf.d/no-stub.conf'
   sudo ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf
   sudo systemctl restart systemd-resolved
   ```

2. Create the files and folders that Docker cannot create correctly by itself (it would make folders owned by root). ```<volumes>``` is your ```VOLUMES_ROOT_PATH```.

   Unbound needs its configuration, listening on port 5053:
   ```
   mkdir -p <volumes>/pihole/etc-unbound && cd <volumes>/pihole/etc-unbound
   curl -fsSLO https://raw.githubusercontent.com/MatthewVance/unbound-docker/master/unbound.conf
   sed -i 's/0.0.0.0@53$/0.0.0.0@5053/' unbound.conf
   touch a-records.conf forward-records.conf
   ```
   Seerr runs as user 1000, Maintainerr and Recyclarr as ```PUID:PGID```:
   ```
   mkdir -p <volumes>/media-server/config/{seerr,maintainerr,recyclarr} && cd <volumes>/media-server/config
   sudo chown 1000:1000 seerr
   sudo chown <PUID>:<PGID> maintainerr recyclarr
   ```
   Grafana runs as user 472:
   ```
   mkdir -p <volumes>/monitoring/grafana/data
   sudo chown 472:root <volumes>/monitoring/grafana/data
   ```
   The monitoring stack also needs ```prometheus/config/prometheus.yaml```, ```grafana/datasource.yaml``` and ```alert-manager/config/alertmanager.yml``` in ```<volumes>/monitoring```. Without them, take ```monitoring``` out of ```ACTIVE_SERVICES```.

3. In ```speedtest/.env```, set ```APP_KEY``` to the output of ```echo "base64:$(openssl rand -base64 32)"```: Speedtest Tracker does not start without it.

4. In ```scrutiny/docker-compose.yml```, list your own disks: Docker refuses to start Scrutiny if ```/dev/sda``` does not exist.

5. From the root of this repository, run
   ```
   ./docker-compose.sh ACTIVE_SERVICES up -d
   ```

Keep ```traefik``` first in ```ACTIVE_SERVICES```: it creates ```traefik-network```, with the subnet that Pi-hole and Unbound need for their fixed addresses. Do not create this network by hand, Docker Compose would refuse it. If you already did, run ```./docker-compose.sh ACTIVE_SERVICES down```, then ```docker network rm traefik-network```, and start again.

## Dashboard

The default dashboard is [homepage from benphelps](https://github.com/benphelps/homepage) (```./homepage```). Most services are already configured to appear on the dashboard when they are up and running.

## Services

| **Application**                 | **Description**                      |                                  
|---------------------------------|--------------------------------------|
| [Jellyfin](https://jellyfin.org) | Handles the work of serving media files to various player clients
| [Seerr](https://github.com/seerr-team/seerr) | Request management UI and media discovery tool for Jellyfin, Sonarr & Radarr ecosystem. Successor of Jellyseerr
| [Sonarr](https://sonarr.tv) | Automatically searches for torrents for TV series, watches for new episodes
| [Radarr](https://radarr.video) | Automatically searches for torrents for Movies                                              
| [Bazarr](https://www.bazarr.media) | Companion application to Sonarr and Radarr that manages and downloads subtitles                                                                        
| [Prowlarr](https://prowlarr.com) | Proxy for various tracker sites. Takes queries from Sonarr/Radarr and translates them into tracker-site-specific queries and relays responses  
| [Jackett](https://github.com/Jackett/Jackett) | Proxy for tracker sites, used by qBittorrent's own search tab
| [FlareSolverr](https://github.com/FlareSolverr/FlareSolverr) | Solves Cloudflare challenges for Prowlarr and Jackett
| [Recyclarr](https://recyclarr.dev) | Syncs the TRaSH Guides quality profiles into Sonarr and Radarr
| [Maintainerr](https://github.com/Maintainerr/Maintainerr) | Removes watched or stale media, by rules set in its interface
| [Autoheal](https://github.com/willfarrell/docker-autoheal) | Restarts the containers labelled `autoheal=true` when they are unhealthy
| [Gluetun](https://github.com/qdm12/gluetun) | VPN client to any VPN service providers
| [QBittorrent](https://www.qbittorrent.org) | BitTorrent client with a web interface. Handles downloads given by Sonarr/Radarr. Use Gluetun network for privacy.
| [Homepage](https://gethomepage.dev)| Home services dashboard
| [Traefik](https://traefik.io) | Reverse proxy. Configures itself automatically and dynamically via labels in Docker
| [Pihole](https://pi-hole.net/)  |  Network-wide software for blocking ads & tracking
| [Unbound](https://github.com/MatthewVance/unbound-docker)  |  Recursive and caching DNS server. Listen only for queries from Pi-hole
| [Prometheus](https://prometheus.io) | Monitoring and alerting system. Prometheus collects metrics from targets by scraping metrics HTTP endpoints
| [Grafana](https://grafana.com/) | Complementing Prometheus, Grafana serves as a dynamic visualization tool that transforms raw data into meaningful insights
| [Nextcloud](https://nextcloud.com) | Open source data storage and synchronization system
| [Speedtest Tracker](https://github.com/alexjustesen/speedtest-tracker) | Internet performance tracking application
| [Portainer](https://www.portainer.io/) | Simplifies Docker container management
| [Dockge](https://github.com/louislam/dockge) | Manages the compose stacks of this repository from a web interface
| [Scrutiny](https://github.com/AnalogJ/scrutiny) | Disk health (S.M.A.R.T.) monitoring

## Upgrading an existing setup

New variables are in the ```.env.template``` files: copy the missing ones to your ```.env``` files before running anything.

- **Traefik**: ```CF_DNS_API_TOKEN``` replaces ```CF_GLOBAL_API_KEY``` and ```CF_API_EMAIL```. Create a token limited to your zone (Zone > Read, DNS > Edit), otherwise certificates are no longer renewed.
- **Pi-hole**: back up ```etc-pihole``` first, v6 migrates it and there is no way back to v5. ```unbound.conf``` must listen on port 5053.
- **Homepage**: the Docker socket proxy is no longer published on the host. Use ```dockerproxy``` and port ```2375``` in Homepage's ```docker.yaml```.
- **Media folders**: everything now lives under ```MEDIA_PATH```. Move ```complete/movies``` and ```complete/tv``` to ```$MEDIA_PATH/movies``` and ```$MEDIA_PATH/tv```, then set the root folders of Radarr and Sonarr to ```/downloads/movies``` and ```/downloads/tv```. Jellyfin's own paths do not change.
- **Radarr, Sonarr and Bazarr** left the VPN container. In Radarr and Sonarr, qBittorrent is at ```gluetun:8082```. In Prowlarr, the apps are at ```http://radarr:7878``` and ```http://sonarr:8989```, and Prowlarr itself at ```http://gluetun:9696```. In Bazarr, use the hosts ```radarr``` and ```sonarr```.
- **Jellyseerr** is now Seerr, the same project under its new name. Stop Jellyseerr, back up ```config/jellyseerr```, rename it to ```config/seerr``` and give it to user 1000 (```chown -R 1000:1000```). Seerr migrates it at its first start. In its settings, use the hosts ```radarr``` and ```sonarr``` and select the new root folders. Run ```docker compose up -d --remove-orphans``` in ```media-server``` to remove the old container.
- **Maintainerr and Recyclarr** are new: create their folders as described in [Initial Setup](#initial-setup).


