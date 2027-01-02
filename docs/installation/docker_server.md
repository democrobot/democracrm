# Docker on One Server

This is how to run DemocraCRM for staging, or for a small production site: one Ubuntu server running the whole stack
with Docker Compose. `compose.prod.yaml` defines these services:

| Service | What it does |
| --- | --- |
| `caddy` | HTTPS proxy, and the only service reachable from outside (ports 80 and 443) |
| `web` | The app, run by Gunicorn. It connects to the database as a role that can't change the schema |
| `migrate` | Applies database migrations on each deploy, then exits |
| `db` | PostgreSQL 18 with PostGIS 3.6 |
| `valkey` | Cache |

## 1. Prepare the server

Start with an Ubuntu Server LTS release on an Intel or AMD (x86-64) machine, because the PostGIS image is only built for
that. 2 CPU cores, 4 GB of memory and 40 GB of disk is a reasonable starting size for staging. On Proxmox, use a virtual
machine rather than an LXC container.

Install Docker Engine and the Compose plugin from
[Docker's own repository](https://docs.docker.com/engine/install/ubuntu/), then get the code:

```sh
git clone https://github.com/democrobot/democracrm.git
cd democracrm
```

!!! warning

    Ports that Docker publishes bypass `ufw` rules. The stack only publishes 80 and 443. To limit who can reach those,
    use the Proxmox firewall, your router or your cloud provider's firewall.

## 2. Create the settings

Pick the host name people will use, and make sure it resolves to the server. On a private network, the server's IP address
works too. Then run one of these:

```sh
# Private network: Caddy makes its own certificate, which browsers warn about
./deploy/make-env.sh staging.example.org

# Reachable from the internet: Caddy gets a Let's Encrypt certificate
./deploy/make-env.sh staging.example.org you@example.org
```

This writes `.env` with new random passwords and a random admin address. Keep a copy somewhere safe, such as a password
manager. The database keeps the passwords it was first created with, so changing them in `.env` later isn't enough.
API keys are optional and go in the same file; see [Configuration](../configuration.md).

## 3. Start it

```sh
docker compose up --detach --build
docker compose ps
```

`.env` sets `COMPOSE_FILE`, so these commands use `compose.prod.yaml`. The `migrate` service is expected to have exited.

Create the first account and a one-time code to log in with:

```sh
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py addstatictoken you@example.org
```

Log in at the `DJANGO_ADMIN_URL` path from `.env`, then [set up two-factor login](../development/security.md#two-factor-login).

## 4. Set up backups

`deploy/backup.sh` writes an encrypted copy of the database and deletes copies older than 14 days. It needs a passphrase
file. Without the passphrase a backup can't be read, so **keep a copy of it somewhere other than this server**.

```sh
sudo sh -c 'umask 077; openssl rand -hex 32 > /etc/democracrm-backup-passphrase'
```

Run it every night by adding this line with `sudo crontab -e`, using the path of your checkout:

```text
15 3 * * * BACKUP_PASSPHRASE_FILE=/etc/democracrm-backup-passphrase /home/ubuntu/democracrm/deploy/backup.sh
```

Backups go to `/var/backups/democracrm`. Copy them to another machine as well, since a backup on the same disk doesn't
survive losing the disk.

### Test a restore

Do this after setting up backups, and again from time to time. It restores into a separate database and leaves the live
one alone:

```sh
sudo BACKUP_PASSPHRASE_FILE=/etc/democracrm-backup-passphrase \
    ./deploy/restore.sh /var/backups/democracrm/FILE.dump.gpg restore_test
docker compose exec db dropdb --username postgres restore_test
```

### Recover from a backup

Restore into a new database as above, named `recovered` for example. Then stop the app and swap the two databases, which
keeps the old one until you're sure:

```sh
docker compose stop web
docker compose exec db psql --username postgres --dbname postgres \
    --command 'ALTER DATABASE democracrm RENAME TO democracrm_old' \
    --command 'ALTER DATABASE recovered RENAME TO democracrm'
docker compose up --detach
```

## Updating

```sh
git pull
docker compose up --detach --build
```

Take a backup first if the update includes migrations. `docker compose logs --follow web` shows the app's log.

!!! danger

    `docker compose down` is safe, but `docker compose down --volumes` deletes the database.
