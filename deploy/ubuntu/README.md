# Ubuntu full Workbench

One Python 3.12 Linux AMD64 container serves Quick-A, Quick-B, Listing and video
discovery at `http://192.168.112.161:8030`. React is built on the MacBook. The
existing `pilot_server` runs one process with three generation workers; no model
or paid video request is made by installation, initialization or health checks.

## Release and private files

The installation root is `/home/xliadmin/apps/aigc-workbench`, UID/GID 1000.
Preserve existing releases and inspect every existing runtime before writing.
Do not use the macOS `install_release.py` venv/LaunchAgent installation here.

```text
compose.yaml                   # copied from the selected committed release
.env                           # AIGC_RELEASE=<40-character Git SHA>, mode 0600
releases/<commit>/              # immutable manifest-verified source and dist
shared/pilot.json              # UID 1000, mode 0600, explicit execution flags
shared/provider.env            # UID 1000, mode 0600, OPENAI_API_KEY only
shared/video-provider.env      # UID 1000, mode 0600, SCRAPECREATORS_API_KEY only
shared/runtime/f01/            # SQLite, assets, snapshots, versions and Evidence
backups/                       # full-runtime archives, separate from credentials
incoming/                      # verified release bundles and installation evidence
```

The example enables both real images and video search. Copy it only to a new
private config; preserve and back up an existing private config before changing
it. Keep the image and video credential files separate. Do not copy a whole
development `.env.local`, put keys in Compose `.env`, pass keys in arguments or
include private files in the Git tree, image or frontend.

Build the committed release on the MacBook using the existing builder:

```bash
backend/.venv/bin/python deploy/build_release.py --output /PRIVATE_PATH/RELEASE.tar.gz
```

The builder exports HEAD and creates `release.json` with the exact commit and
every packaged file's SHA-256, including the production frontend. Transfer the
bundle, check its SHA-256, and use `verified_extract` in `deploy/install_release.py`
to extract into a new `releases/<commit>` directory. Do not run that module's
macOS installer. Dockerfile needs this exported release, including `frontend/dist`
and `release.json`; an ordinary checkout is not a complete build context.

## Host proxy and boundaries

Compose uses `network_mode: host`, without port mappings. It binds the Pilot
only to `192.168.112.161:8030` and retains its Host, Origin and trusted-network
checks. The separate existing Nginx, NAS and other application services are not
part of this Compose project.

HTTP and HTTPS proxy variables point to the already running host Mihomo at
`http://127.0.0.1:7890`. With Linux host networking this loopback address is
reachable inside the app. Build network and proxy arguments are scoped to this
image; do not change Docker daemon networking or Mihomo. `NO_PROXY` includes
the exact local service IP, loopback and local names. The subnet entry is also
provided for clients supporting CIDR; Python urllib relies on the exact IP/name
entries. No global system proxy or DNS change is required.

Video metadata requests use the configured HTTPS proxy. Existing permission-gated
MP4 retrieval still uses its validated direct CDN transport; it does not inherit
the metadata proxy or bypass download restrictions. `/tmp` is a 512 MiB tmpfs for
the current two-download limit of 100 MiB each. Actual permitted TikTok MP4
download acceptance remains separate from deployment.

## Build, initialize and start

Run from the installation root with private files and directories already
provisioned. Docker and its boot service must be available to this user.

```bash
docker compose config --quiet
docker compose build app
docker compose run --rm --no-deps --entrypoint python app /app/deploy/ubuntu/init_runtime.py
docker compose up -d --no-build app
docker compose ps
```

Initialization uses the real store migrations to create and verify V16, without
loading credentials or starting workers. It refuses any nonempty data directory
or symlinked path. An existing database must be protected and backed up; never
rerun initialization to upgrade it or delete it to obtain a fresh instance.
Normal Pilot startup requires an existing database and applies supported schema
migrations. Preserve the entire runtime, not only `workbench.sqlite3`.

```bash
docker compose logs --tail 100 -f app
docker compose restart app
docker compose stop app
docker compose up -d --no-build app
```

`restart: unless-stopped` and Docker's enabled boot service restore an app that
was running before reboot. A deliberately stopped app remains stopped. Do not
reboot the host or restart unrelated services for acceptance. Health checks use
direct local HTTP. Verify provider HTTPS/TLS and private-key loading from the
actual app container, and verify LAN UI/API and data persistence after restarting
only this container. Do not use model generation or paid video search as a
deployment probe.

## Backup, update and rollback

Before update, stop this app and create a uniquely named complete backup:

```bash
docker compose stop app
docker compose run --rm --no-deps -v "$PWD/backups:/srv/aigc/backups" --entrypoint python app \
  -m aigc_workbench.pilot_backup create --runtime-root /srv/aigc/runtime \
  --data-dir /srv/aigc/runtime/f01 --destination /srv/aigc/backups/UNIQUE_NAME
docker compose run --rm --no-deps -v "$PWD/backups:/srv/aigc/backups" --entrypoint python app \
  -m aigc_workbench.pilot_backup verify --archive /srv/aigc/backups/UNIQUE_NAME
```

Also preserve the private Pilot config, Compose file and release identity next to
the archive, with hashes; exclude credential files from ordinary backups. Install
the next verified release without replacing old files, update `AIGC_RELEASE`,
copy its Compose file, build its image and start with `up -d --no-build app`.

For compatible schema rollback, stop and back up the current app, select an
installed previous full-workbench SHA and its matching Compose file, then start
it. Do not overwrite live data. The retained old Quick-A snapshot is not a V16
rollback target.

For incompatible schemas, restore the matching backup into a new absent directory:

```bash
docker compose run --rm --no-deps -v "$PWD/backups:/srv/aigc/backups" \
  -v "$PWD/shared:/srv/aigc/shared" --entrypoint python app \
  -m aigc_workbench.pilot_backup restore --archive /srv/aigc/backups/UNIQUE_NAME \
  --destination /srv/aigc/shared/NEW_RESTORED_RUNTIME
```

Verify the restored inventory, inspect the returned path mapping and preserve
newer data before switching. `AIGC_RUNTIME_PATH` in private Compose `.env` can
select `./shared/NEW_RESTORED_RUNTIME` while keeping `/srv/aigc/runtime` inside
the container; adjust the private Pilot path mapping if required by the archive.
Never use `down -v`, prune, overwrite old releases or silently merge databases.
