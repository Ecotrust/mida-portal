# MidA Development Environment Setup

This is a guide to running a local MidA portal. The local stack builds the shared Madrona base and MidA portal overlay. mp-\* and madrona-\* repos are [bind mounts](https://docs.docker.com/engine/storage/bind-mounts/) for development.

## Prerequisites

- Docker Desktop or Docker Engine with the Compose v2 plugin
- Python 3.8+
- Git
- [go-task](https://taskfile.dev/installation/) (`brew install go-task` on macOS)

## Create the workspace

Keep `madrona-portal` and `madrona-apps` as siblings. The MidA Taskfile and Compose files depend on this layout.

First, create the initial folders and clone MidA into its final location:

macOS/Linux:

```bash
mkdir -p portals/madrona-apps
git clone --branch main https://github.com/Ecotrust/mida-portal.git portals/madrona-apps/mida-portal
cd portals/madrona-apps/mida-portal
python3 scripts/boostrap_development.py
```

Windows PowerShell:

```bash
New-Item -ItemType Directory -Force portals/madrona-apps
git clone --branch main https://github.com/Ecotrust/mida-portal.git portals/madrona-apps/mida-portal
Set-Location portals/madrona-apps/mida-portal
py scripts/boostrap_development.py
```

The script reads `scripts/development_repositories.json` and clones the framework and shared modules into the required sibling locations. New clones use the latest commit on each repository's `main` branch. Existing valid checkouts are left unchanged by default, so rerunning the script will not overwrite local work. The manifest tracks branches, not fixed commits: it does not guarantee identical versions across setups.

To preview the operations without changing files, add `--dry-run`.

To fast-forward existing repositories later, first commit or stash any local changes, then run:

```bash
python3 scripts/boostrap_development.py --update-existing
```

This updates only the repositories listed in the manifest, not MidA itself. Update MidA separately with `git pull --ff-only` from its `main` branch. The script stops if a listed checkout has local changes, is on a different branch, has a different origin, or cannot be fast-forwarded. Updates completed before an error remain in place.

On Windows, use `py scripts\boostrap_development.py --update-existing`.
For Windows Docker development commands below, use WSL 2; the Taskfile includes POSIX shell commands.

The resulting workspace has `madrona-portal/` and `madrona-apps/` as siblings, with `mida-portal/` and the shared modules beneath `madrona-apps/`.

## Configure local services

The bootstrap script creates `docker/static`, `docker/media`, and `docker/backups/sql`. It also creates `docker/.env` from the template with new random values for `SECRET_KEY`, `DB_PASSWORD`, `REDIS_PASSWORD`, and `DJANGO_SUPERUSER_PASSWORD`. Existing environment files are never overwritten, so rerunning the script preserves your configuration.

The generated superuser password is in `docker/.env`. Keep this file private and retain it when using an existing database; changing its database password does not change the password stored in the database.

*Please Note*:
* The template uses Django development settings and reCAPTCHA test keys. 
* MidA is available on port `8001` (http://localhost:8001)
* Database host port defaults to `5433`.

## Build and start

From the `mida-portal` repository root, build the shared base image and MidA development image.

```bash
task build-base
task build-portal
```

### Do you have a database to import?

<details>
<summary><strong>Yes</strong>, I have a database to import</summary>

```bash
task up
```

This might take a minute, but after `task up` the dev stack should be running and you can detatch or open a new terminal and run:

```bash
./scripts/db-restore.sh /path/to/mida-dump.sql
task manage -- migrate
task manage -- compress
task manage -- collectstatic
```

The `db-restore.sh` script imports a SQL file into the Docker `db` service.  

</details>

<details>
<summary><strong>No</strong>, I do not have a database to import</summary>

```bash
task init
```

`task init` runs the application entrypoint with `DB_INIT=1`; use it only for a fresh development database. Once initialized, start the stack with `task up`. These tasks run Compose attached to the terminal; use `task down` to stop and remove the containers while preserving named database volumes.

</details>

---  

Open <http://localhost:8001/>

## Taskfile commands

Run tasks from the MidA repository root. `task --list` shows the current descriptions:

| Command | Purpose |
| --- | --- |
| `task build-base` | Builds a madrona-portal image – *Run initially and when requirements (e.g., new pip package, docker-requirements.txt) change in madrona-portal, mp-\*, or madrona-\** |
| `task build-portal` | Builds a mida-portal dev image – *Run initially and when requirements (e.g., new pip package, docker-requirements.txt) change in mida-portal* |
| `task up` | Start the stack (Docker up) |
| `task down` | Stop the stack (Docker down) |
| `task logs` | See the stack logs (Docker logs) |
| `task manage -- migrate` | Run a Django management command in the app container |
| `task shell` | Open the Django shell in the app container |
| `task init` | Initialize a fresh database and Docker up |

## Troubleshooting and tips

- If the app port is occupied, change `APP_PORT` in `docker/.env`
- After changing a Python dependency in `docker/requirements.txt`, run `task build-portal` again
- After shared dependency changes, run `task build-base` followed by `task build-portal`