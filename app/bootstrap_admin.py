"""One-time, interactive administrator initialization for a fresh deployment."""

import argparse
import getpass
from dataclasses import dataclass

import pyotp
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models.admin import Admin
from app.services.auth import create_admin


class PasswordPolicyError(ValueError):
    """Raised when the bootstrap password is not strong enough."""


class AdministratorAlreadyInitialized(RuntimeError):
    """Raised when an administrator already exists."""


@dataclass(frozen=True)
class TotpEnrollment:
    username: str
    provisioning_uri: str

    def output_lines(self) -> tuple[str, str, str, str]:
        return (
            "Administrator bootstrap complete.",
            f"Administrator username: {self.username}",
            "Enroll this TOTP provisioning URI in your authenticator application:",
            self.provisioning_uri,
        )


def validate_password(password: str) -> None:
    if len(password) < 14:
        raise PasswordPolicyError("Password must contain at least 14 characters.")
    if any(character.isspace() for character in password):
        raise PasswordPolicyError("Password must not contain whitespace.")
    if not any(character.islower() for character in password):
        raise PasswordPolicyError("Password must include a lowercase letter.")
    if not any(character.isupper() for character in password):
        raise PasswordPolicyError("Password must include an uppercase letter.")
    if not any(character.isdigit() for character in password):
        raise PasswordPolicyError("Password must include a digit.")
    if not any(not character.isalnum() for character in password):
        raise PasswordPolicyError("Password must include a symbol.")


def bootstrap_admin(session: Session, username: str, password: str, issuer: str) -> TotpEnrollment:
    username = username.strip()
    if not username or len(username) > 64:
        raise ValueError("Username must contain between 1 and 64 characters.")
    validate_password(password)
    if session.scalar(select(Admin.id).limit(1)) is not None:
        raise AdministratorAlreadyInitialized("An administrator is already initialized.")

    administrator = create_admin(session, username, password)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise AdministratorAlreadyInitialized("An administrator is already initialized.") from error

    return TotpEnrollment(
        username=administrator.username,
        provisioning_uri=pyotp.TOTP(administrator.totp_secret).provisioning_uri(
            name=administrator.username,
            issuer_name=issuer,
        ),
    )


def _prompt_password() -> str:
    password = getpass.getpass("Administrator password: ")
    confirmation = getpass.getpass("Confirm administrator password: ")
    if password != confirmation:
        raise PasswordPolicyError("The password confirmation does not match.")
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize the one administrator account for a fresh deployment.")
    parser.add_argument("--username", required=True, help="Administrator username")
    args = parser.parse_args()

    try:
        password = _prompt_password()
        with SessionLocal() as session:
            enrollment = bootstrap_admin(session, args.username, password, get_settings().totp_issuer)
    except (AdministratorAlreadyInitialized, PasswordPolicyError, ValueError) as error:
        parser.error(str(error))

    for line in enrollment.output_lines():
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
