import pyotp

from app.services.auth import hash_password, verify_password, verify_totp


def test_password_hash_verifies_only_correct_password() -> None:
    password_hash = hash_password("correct horse battery staple")

    assert verify_password("correct horse battery staple", password_hash) is True
    assert verify_password("not the password", password_hash) is False


def test_totp_verifies_current_code() -> None:
    secret = pyotp.random_base32()

    assert verify_totp(secret, pyotp.TOTP(secret).now()) is True
