# 1Panel LAN deployment design

## Goal

Deploy the Broadband Asset Register on the Feiniu NAS through 1Panel while
keeping the first release available only on the home LAN at
`broadband.botuzhiyue.com`.

## Boundary and ownership

- 1Panel's OpenResty is the sole listener for host ports 80 and 443.
- 1Panel terminates HTTPS and reverse-proxies the named website to the
  application container.
- The application Compose stack no longer starts Caddy and does not publish
  its application port to the LAN or Internet.
- SQLite, uploads, backups, and fnOS management services remain unpublished.
- Application data is stored under
  `/vol1/1000/app_data/broadband-asset-register`.

## Phase 1: LAN-only access

1. Provide `broadband.botuzhiyue.com -> 192.168.31.30` through the LAN DNS
   service (router local DNS, Pi-hole/AdGuard Home, or an equivalent split-DNS
   resolver). Public DNS must not be relied on for this private address.
2. Install and protect 1Panel with a non-default security entrance, strong
   credentials, and two-factor authentication where available.
3. Install 1Panel OpenResty and create a reverse-proxy website for
   `broadband.botuzhiyue.com`.
4. Configure the project's internal upstream connection and enable HTTPS.
   A locally trusted certificate or internal CA is acceptable for Phase 1;
   browsers must trust it before the site is treated as healthy.
5. Validate an empty-data startup, one-time administrator bootstrap, login,
   backup creation, and isolated restore rehearsal.

## Phase 2: public access later

1. Change the public DNS A record for `broadband.botuzhiyue.com` to the
   router's public IPv4 address.
2. Forward TCP 80 and TCP 443 only to NAS `192.168.31.30`.
3. Obtain an ACME certificate through 1Panel and enable HTTP-to-HTTPS
   redirect.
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

- `https://broadband.botuzhiyue.com` resolves and opens from a LAN client.
- The app port is not directly reachable from LAN clients.
- 1Panel is the only process listening publicly on ports 80 and 443.
- Administrator bootstrap/login and backup/restore checks pass.
