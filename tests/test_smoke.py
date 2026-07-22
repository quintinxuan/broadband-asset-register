from pathlib import Path

import yaml


def test_caddy_receives_only_the_domain_and_binds_https_to_the_nas_lan_ip() -> None:
    compose = yaml.safe_load(Path("compose.yml").read_text(encoding="utf-8"))

    assert set(compose["services"]) == {"app", "caddy"}
    assert "ports" not in compose["services"]["app"]
    assert compose["services"]["app"]["env_file"] == ".env"
    assert "env_file" not in compose["services"]["caddy"]
    assert compose["services"]["caddy"]["environment"] == {"DOMAIN": "${DOMAIN}"}
    assert compose["services"]["caddy"]["ports"] == ["${NAS_LAN_IP}:8443:443"]
    assert compose["services"]["app"]["networks"] == ["private_net"]
    assert compose["services"]["caddy"]["networks"] == ["private_net"]
    assert compose["networks"]["private_net"]["ipam"]["config"][0]["subnet"] == "172.28.0.0/24"


def test_caddy_and_backup_assets_define_secure_proxy_and_failure_behavior() -> None:
    caddyfile = Path("deploy/Caddyfile").read_text(encoding="utf-8")
    backup_script = Path("deploy/backup.sh").read_text(encoding="utf-8")

    assert "reverse_proxy app:8000" in caddyfile
    assert "tls internal" in caddyfile
    assert "set -e" in backup_script
    assert "create_backup" in backup_script


def test_nas_runbook_covers_network_certificate_secrets_backup_and_restore() -> None:
    runbook = Path("deploy/README.md").read_text(encoding="utf-8").lower()

    for required_term in (
        "static",
        "dns",
        "443",
        "certificate",
        ".env",
        "random",
        "daily",
        "restore",
        "separate directory",
    ):
        assert required_term in runbook


def test_nas_runbook_matches_the_1panel_managed_8443_lan_deployment() -> None:
    runbook = Path("deploy/README.md").read_text(encoding="utf-8").lower()

    for required_term in (
        "1panel",
        "8443",
        "broadband.botuzhiyue.com",
        "192.168.31.30",
        "split dns",
        "internal certificate",
    ):
        assert required_term in runbook


def test_environment_template_provides_the_caddy_domain_setting() -> None:
    environment_template = Path(".env.example").read_text(encoding="utf-8")

    assert "DOMAIN=broadband.example.com" in environment_template
    assert "NAS_LAN_IP=192.168.31.30" in environment_template
