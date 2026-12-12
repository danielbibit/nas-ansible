# Daniel's NAS
## About
NAS (Network Attached Storage) is a type of server primarily used for file sharing on the network,
but in the context of home users usually has many more features.

In this context, for the last 5 years I have managed my own home server,
having a linux machine on 24/7 is really useful, not only can I share all my files across my devices,
I have Virtual machines running automation stuff and work related environments.
On top of all that, you can have a really nice media center,
having your movies, music, shows and photos being served on the network is really cool.

This project has had many prior iterations, starting with OpenMediaVault, a Linux distro specifically
tailored to NAS, to the final decision to manage my own linux install.

This current iteration uses ansible to manage the server,
serving as a tool to deploy changes and save the server definitions as code.
Although this project is tailor-made for my needs, I believe it can be very useful as a boilerplate
to implement a similar server, you can check the pre requisites section to get started.

## Features
### Server setup
* Users and group creation
* Email setup
* SAMBA setup
* Auto container upgrades

### Network setup
* DDNS Cloudflare Auto Update
* VPN for torrent client
* Cloudflare tunnel for public services
* Reverse Proxy NGINX
* Reverse Proxy with Traefik
* Authentik - Identity provider for single sign-on
* Tailscale - Remote access, the NAS also routes its local network

### Media and Downloads
* qBittorrent - Torrent client
* Jackett - Torrent source aggregator
* Sonarr - TV Shows automatic download
* Radarr - Movies automatic download
* Bazarr - Subtitle management
* Plex - Media server

### Backups
3-2-1 Backup strategy using the following technologies:
* ZFS Snapshots - Quick container restore
* Borg - Local backup
* Restic - Cloud backup to Backblaze B2

The following are backed up:
* Docker containers
* Immich library
* Home Assistant
* Documents

### Monitoring and reports
#### All nodes
* Grafana Alloy - System metrics (built-in node_exporter) and logs, pushed to the NAS

#### Proxmox nodes
* Tailscale - Lets nodes on other networks push to the NAS

#### NAS
* Smartmon disk monitoring with daily tests and monthly email report
* ZFS monitoring - Pool, disk, scrub and dataset metrics
* smartctl_exporter - SMART metrics for every disk, scraped by Prometheus
* Prometheus - Receives the metrics pushed by Alloy
* Loki - Receives the logs pushed by Alloy
* Grafana - Dashboards for nodes, containers, ZFS and SMART
* Grafana - Email alerts for nodes, containers and SMART

Dashboards and alerts are written in Python with the
[Grafana Foundation SDK](https://github.com/grafana/grafana-foundation-sdk),
in `dashboards_python/` and `alerts_python/`. The grafana role generates them
with `scripts/generate_dashboards.sh` and `scripts/generate_alerts.sh`,
and the generated JSON is committed in `roles/grafana/files/`.

## Prerequisites
### OS setup - Ubuntu
This project runs against a physical machine running the latest Ubuntu LTS version.
Make sure you have a clean install, and have SSH access on your local network.

### Filesystem setup - ZFS
ZFS features are used on some tasks, it will be pretty difficult to use another filesystem.
This project *DOES NOT* set up or manage it, you should take your time to set it up properly,
before attempting to use this project.

### Email
You will need an SMTP service that allows using a plain text password for authentication,
I recommend using AWS SES.

### Network
* Setup your server with a static IP locally, you'll avoid a bunch of headaches.
* This projects comes with a reverse proxy and DDNS updates, but **BE CAREFUL**,
it's not a good idea to expose services that you don't need online, if you want
to access the whole server online, I strongly recommend setting up a VPN (Wireguard, OpenVPN).
* See [docs/network.md](docs/network.md) for details on DDNS, Cloudflare Tunnel and Tailscale.

### Hardware

#### My Setup

- **Case:** Fractal Design Define R5
- **Motherboard:** ASRock B250M-HDV
- **CPU:** Intel Pentium G4560 @ 3.50GHz (2 cores / 4 threads)
- **RAM:** 20GB DDR4 (16GB + 4GB mixed sticks)
- **Boot/OS drive:** Samsung SSD 850 120GB
- **Storage pool (`Storage`):** 4x mirrored pairs of 4TB drives (WD Purple, WD Red, Seagate IronWolf, Seagate Barracuda) → ~14.5TB usable

#### Minimum Requirements

- **CPU:** Any x86-64 processor (low-power preferred, Intel N-series, Celeron, or Pentium work great)
- **RAM:** 8GB minimum, 16GB+ recommended (Plex transcoding and containers are memory-hungry)
- **OS drive:** Dedicated SSD, 120GB or more
- **Storage:** At least 2 drives for ZFS mirroring. This project relies on ZFS features
- **SATA ports:** Enough for your drive count; check your motherboard specs before buying drives

## Configuration
Make a copy of the example inventory, and change the values in
inventories/your_inventory/inventory.yml to match your server configuration.
```sh
cp -r inventories/example inventories/your_inventory
```
All the default configuration are stored inside the roles (role_name/defaults/main.yml).

You can override any of these values in your inventory file, just add the desired
variable with the new value to your inventories/your_inventory/group_vars/your_inventory.yml

The order of precedence of this project is:
1. Project group_vars
2. Role defaults

## Running
### Setting up
The recommended way to run this project is using VSCode Dev Container feature,
this way you can edit your files, and don't have to worry about setting up ansible.

1. Clone or Fork this repository
2. Open project with VSCode
3. Open in Container

If you don't want to use VSCode, you can build the container yourself,
or setup the project manually using uv (`uv sync`).

### Notes for MacOS
* When using docker with OrbStack, force the local network permission by disabling access to container by domain.
You can re-enable it after.

### Running a playbook
```sh
# Default playbook for the full NAS server
uv run ansible-playbook playbooks/nas.yml -i inventories/nas/inventory.yml --diff --check

# Playbook for observability nodes, installs Alloy
uv run ansible-playbook playbooks/exporters.yml -i inventories/nas/inventory.yml --diff --check

# Playbook for Proxmox hosts, installs Tailscale and Alloy
uv run ansible-playbook playbooks/proxmox.yml -i inventories/proxmox/inventory.yml --diff --check
```

To run a tag:
```sh
# Single tag
uv run ansible-playbook playbooks/nas.yml -i inventories/nas/inventory.yml --diff --tags docker --check

# Multiple tags
uv run ansible-playbook playbooks/nas.yml -i inventories/nas/inventory.yml --diff --tags docker,system --check
```
## Media
### Hardware
![NAS Case](assets/nas_define_r5_case.png)

### Grafana
![Node Dashboards](assets/grafana_dashboard_node_stats.png)
![Containers Dashboards](assets/grafana_dashboard_containers.png)
![Grafana Logs](assets/grafana_logs.png)

### Email reports
![Drive Failure](assets/reports_drive_failed.png)
![ZFS Scrub](assets/reports_zfs_scrub.png)
## TODO
* Setup local backup (In progress)
* Setup cloud backup (In progress)
