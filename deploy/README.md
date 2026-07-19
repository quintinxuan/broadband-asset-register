# Feiniu NAS deployment runbook

## Prepare the NAS and network

1. Give the NAS a static LAN IP through its DHCP reservation or local network settings.
2. Create a DNS record for the chosen `DOMAIN` (for example, `broadband.example.com`) that resolves to the public IP address used by the router.
3. Forward only TCP `443` from the router to the NAS static LAN IP. Do not forward the app port, SQLite, uploads, backup storage, or fnOS management ports.
4. Create `.env` from `.env.example`. Replace `SECRET_KEY` and `PASSWORD_ENCRYPTION_KEY` with random values; set `DOMAIN` to the DNS name. Do not reuse the placeholder values.

## Start and validate HTTPS

From the repository root on the NAS, create the persistent directories and start the stack:

```sh
mkdir -p data uploads backups
docker compose up -d --build
```

Caddy is the only published container port and proxies HTTPS to `app:8000` over the Docker network. Confirm the certificate validates from a network outside the LAN (for example, a mobile connection) and that the browser shows a valid certificate for `DOMAIN`.

## Initialize the administrator once

After the stack is healthy, initialize the sole application administrator from an interactive terminal on the NAS. The command prompts twice for a strong password; do not provide a password as a command-line argument. It prints a TOTP provisioning URI for enrollment in an authenticator application, not the password.

```sh
docker compose exec -it app python -m app.bootstrap_admin --username admin
```

This command succeeds only when no administrator exists. Store the TOTP enrollment data securely while enrolling it, then use the web login form with the username, password, and current TOTP code.

## Daily backup and restore rehearsal

Schedule a daily NAS task to execute `deploy/backup.sh` from the repository root. The script uses the application backup service and exits non-zero if Docker or the backup operation fails. Backups keep 30 days of dated ZIP archives containing a SQLite backup, attachment files, and `uploads-manifest.json`.

Run a restore test before production use and at least quarterly. Extract one archive into a separate directory, inspect the manifest, and open the copied `database.sqlite3` there. Never test restore by overwriting the live `data/` or `uploads/` directories.
