# 1Panel LAN deployment design

## Goal

Deploy the Broadband Asset Register on the Feiniu NAS through 1Panel while
keeping the first release available only on the home LAN at
`broadband.botuzhiyue.com`.

## Boundary and ownership

- fnOS retains host ports 80 and 443 for its management services.
- 1Panel manages the Compose lifecycle but is not the website proxy.
- The application Compose stack includes Caddy, which publishes only host
  port 8443 for HTTPS; the application port is not published.
- SQLite, uploads, backups, and fnOS management services remain unpublished.
- Application data is stored under
  `/vol1/1000/app_data/broadband-asset-register`.

## Phase 1: LAN-only access

1. Provide `broadband.botuzhiyue.com -> 192.168.31.30` through the LAN DNS
   service (router local DNS, Pi-hole/AdGuard Home, or an equivalent split-DNS
   resolver). Public DNS must not be relied on for this private address.
2. Install and protect 1Panel with a non-default security entrance, strong
   credentials, and two-factor authentication where available.
3. Use 1Panel to manage the application's Compose project; do not create a
   1Panel Website because fnOS owns ports 80 and 443.
4. Open `https://broadband.botuzhiyue.com:8443`. Caddy provides HTTPS with
   an internal certificate in Phase 1; browsers must trust its local root CA.
5. Validate an empty-data startup, one-time administrator bootstrap, login,
   backup creation, and isolated restore rehearsal.

## Phase 2: public access later

1. Move the external proxy role to a separate host or VM that can own ports
   80 and 443 without changing fnOS configuration.
2. Change public DNS and forward only TCP 80 and TCP 443 to that proxy.
3. Obtain an ACME certificate at the external proxy.
4. Re-run the external HTTPS, login, backup, and restore checks.

No application data migration or Compose redesign is expected between the two
phases; only DNS, router forwarding, and certificate configuration change.

## Failure handling

- If port 80 or 443 is already occupied, identify the service before
  installation and do not stop or replace fnOS services automatically.
- If the internal DNS entry is absent, the service may still be reached by a
  temporary host mapping for validation, but that mapping is not a deployment
  substitute.
- If a trusted LAN certificate is not available, keep the site LAN-only and
  postpone enabling public HTTPS rather than exposing the app port directly.

## Validation criteria

- `https://broadband.botuzhiyue.com:8443` resolves and opens from a LAN client.
- The app port is not directly reachable from LAN clients.
- Caddy is the only project process listening on host port 8443.
- Administrator bootstrap/login and backup/restore checks pass.
