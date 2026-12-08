---
name: lokaj-serving
description: Deploy web applications, static sites, and raw TCP services to the 'lokaj' VPS using Kamal 2. Use when the user wants to deploy a project, containerize an app, or troubleshoot a deployment on the lokaj server.
disable-model-invocation: true
---

# Lokaj Serving Skill

This document explains how to deploy projects to the user's primary VPS, named **lokaj**.

## Infrastructure Overview (as of June 2026)

*   **Server Name:** `lokaj`
*   **Provider:** Forpsi (Czechia)
*   **Specs:** Basic Plan (2 vCPU AMD, 4 GB RAM, 40 GB NVMe)
*   **IP Address:** `194.182.85.8`
*   **Admin SSH Port:** `47342` (Passwordless, key is on `mbp16`)
*   **Deployment Tool:** Kamal 2
*   **Container Registry:** GitHub Container Registry (`ghcr.io`)
*   **Registry Password:** Exported locally as `$KAMAL_REGISTRY_PASSWORD` (Classic PAT)
*   **Infrastructure Repo:** `~/dev/lokaj` (Contains Ansible bootstrap scripts, monitoring/alert scripts, and small utility services)
*   **Alerting & Monitoring:** Discord webhook (`lokaj-notify`), systemd boot notify, PAM SSH login alerts, twice-daily health checks (disk, RAM, OOM, CPU load), 15-minute container watchdog, and daily backup traps.

## Important URLs

*   **VPS Management (Zotavovací konzole, restarts):** [https://admin.forpsi.com/serverhosting/vps-detail.php?id=33017](https://admin.forpsi.com/serverhosting/vps-detail.php?id=33017)
*   **DNS Management:** [https://admin.forpsi.com/domain/domains-list.php](https://admin.forpsi.com/domain/domains-list.php)

## Deployment Workflows

There are two types of deployments. Focus primarily on **Standalone Projects**.

### 1. Standalone Projects (Primary Workflow)
These are full applications (Dart, Jaspr, static sites) that live in their own Git repositories (e.g., `~/dev/blanictiroboti.cz`).

1.  **Containerize:** Create a `Dockerfile` in the project root. (For static sites, use a multi-stage build that outputs to `nginx:alpine`).
2.  **Configure Kamal:** Create `config/deploy.yml` (see templates below).
3.  **Secrets:** Kamal 2 requires explicit secret mapping. Run:
    ```bash
    mkdir -p .kamal
    echo "KAMAL_REGISTRY_PASSWORD=\$KAMAL_REGISTRY_PASSWORD" > .kamal/secrets
    echo ".kamal/secrets" >> .gitignore
    ```
4.  **DNS Check:** Halt and ask the user to point the domain's A record to `194.182.85.8` using the Forpsi DNS URL. **Warn the user that DNS propagation takes time.** Do not proceed until the user confirms propagation.
5.  **Git Commit:** Halt and ask the user to commit the new `Dockerfile` and `config/deploy.yml` to Git. (See Gotcha #1).
6.  **Deploy:** Ensure OrbStack is running, then execute `kamal setup` (for first-time deployments) or `kamal deploy` (for updates).

### 2. Utility Services (Secondary Workflow)
If the user wants to deploy a tiny, "dumb" service (like a simple Nginx redirect or a default fallback page), it should live in the infrastructure repo.

1.  Create a new folder in `~/dev/lokaj/services/`.
2.  Add the `Dockerfile` and `config/deploy.yml`.
3.  Follow the Secrets, DNS, and Git Commit steps above.
4.  Deploy by running `make deploy-services` from the root of `~/dev/lokaj`.

## Kamal 2 Configuration Templates

### Standard Web App / Static Site
```yaml
service: project-name
image: ghcr.io/filiph/project-name

servers:
  - 194.182.85.8

proxy:
  ssl: true
  hosts:
    - example.com
    - www.example.com
  healthcheck:
    path: /   # CRITICAL: See Gotcha #2

registry:
  server: ghcr.io
  username: filiph
  password:
    - KAMAL_REGISTRY_PASSWORD

ssh:
  user: deploy
  port: 47342

builder:
  arch: amd64 # CRITICAL: Building on Apple Silicon for AMD64 server
```

### Raw TCP / Non-Web Service (e.g., SSH Game)
*Note: This pattern is theoretical and untested as of June 2026. Kamal 2 is heavily optimized for HTTP.*

```yaml
service: ssh-game-infra # Dummy main service
image: ghcr.io/filiph/ssh-game

servers:
  - 194.182.85.8

proxy: false # Disable HTTP proxy for the main service

registry:
  server: ghcr.io
  username: filiph
  password:
    - KAMAL_REGISTRY_PASSWORD

ssh:
  user: deploy
  port: 47342

builder:
  arch: amd64

# Run the actual game as an unproxied accessory
accessories:
  game:
    image: ghcr.io/filiph/ssh-game:latest
    host: 194.182.85.8
    port: "0.0.0.0:22:22" # Bind directly to host port 22
    options:
      restart: always
    env:
      clear:
        TERM: xterm-256color
```

## Known Gotchas & Snafus

### 1. The "Dirty Git Repo" Crash
**Symptom:** `ERROR: failed to build: failed to solve: failed to read dockerfile: open Dockerfile: no such file or directory`
**Cause:** Kamal clones the local Git repository into a temporary folder before building. If the `Dockerfile` or `deploy.yml` are uncommitted, the clone won't see them.
**Action:** Always halt and ask the user to commit infrastructure files before running `kamal deploy`.

### 2. The "Target Failed to Become Healthy" Crash
**Symptom:** `Error: target failed to become healthy within configured timeout (30s)`
**Cause:** Kamal 2 pings the container before routing traffic. By default, it expects a `200 OK` at the `/up` path (a Ruby on Rails convention). If deploying a static Nginx site or a Dart app without an `/up` route, it returns a 404, and Kamal kills the container.
**Action:** Ensure `proxy.healthcheck.path: /` is set in `deploy.yml` for non-Ruby web apps.

### 3. The macOS Builder Architecture Mismatch
**Symptom:** `ERROR (Kamal::ConfigurationError): builder: Builder arch not set`
**Cause:** Building on an M-series Mac (`arm64`) for a Forpsi VPS (`amd64`).
**Action:** Always include `builder: arch: amd64` in `deploy.yml`.

### 4. OrbStack Must Be Running
**Symptom:** `failed to connect to the docker API at unix:///Users/filiph/.orbstack/run/docker.sock`
**Cause:** Kamal builds images locally before pushing.
**Action:** Remind the user to open OrbStack.

### 5. The "Accessory Restart Policy" Validation Crash
**Symptom:** `ERROR (Kamal::ConfigurationError): accessories/...: Cannot set restart policy in docker options, unless-stopped is required`
**Cause:** Kamal 2 validates that the restart policy for accessories in docker options must be exactly `unless-stopped` if set, or not set at all.
**Action:** Change `restart: always` to `restart: unless-stopped` under the accessory's `options:` section, or remove the restart policy entirely (Kamal will automatically set `unless-stopped`).

### 6. The Top-Level "proxy: false" Syntax Error
**Symptom:** `ERROR (Kamal::ConfigurationError): proxy: should be a hash`
**Cause:** In Kamal 2, you cannot disable the proxy using `proxy: false` at the top level of `deploy.yml`. The proxy must be disabled per-role in the `servers` block.
**Action:** Remove the top-level `proxy: false` option and set `proxy: false` under the server roles configuration instead (e.g., `servers: web: hosts: [...] proxy: false`).

### 7. The "Repository Name Duplication" Bug
**Symptom:** Build/push fails with invalid repository name, or `kamal config` output shows `:repository: ghcr.io/ghcr.io/username/service`.
**Cause:** When `registry.server` is configured (e.g. `ghcr.io`), Kamal automatically prepends it to the image name. If your top-level `image` parameter already includes the domain prefix (e.g. `ghcr.io/username/service`), the domain gets duplicated.
**Action:** Use the format `image: username/service` (e.g., `filiph/pokerd`) at the top level instead of the fully qualified URL.

### 8. Accessories Are Not Updated via "kamal deploy"
**Symptom:** You push code updates and run `kamal deploy`, but your accessory containers still run the old code or configuration.
**Cause:** Accessories in Kamal are managed independently and are not updated or restarted during standard `kamal deploy` commands.
**Action:** Run `kamal accessory reboot <name> -c <config-path>` to force accessories to pull the latest image and restart.

### 9. The "SSH Shell -c Option" Game Crash
**Symptom:** Connecting via non-interactive SSH or specific clients fails with game-level argument parsing errors (such as `Could not find an option or flag "-c"`).
**Cause:** OpenSSH executes the `ForceCommand` or login shell as `$SHELL -c "/usr/local/bin/game"`. If the login shell of the user inside the container is set to the game binary itself, it receives `-c` as an argument, throwing errors.
**Action:** Set the login shell of the user inside the Docker container to `/bin/sh` (or another standard shell) and use `ForceCommand /usr/local/bin/game` in `sshd_config` to seamlessly and securely handle command invocation.

## Troubleshooting Protocol

If a deployment fails:
1.  **Do not wait for user instruction.**
2.  Immediately fetch the logs to determine the root cause.
    *   For app crashes: `kamal app logs`
    *   For routing/SSL issues: `kamal proxy logs`
3.  Analyze the logs and present the user with the likely cause and a proposed fix.
