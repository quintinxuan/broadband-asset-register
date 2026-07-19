from cryptography.fernet import Fernet

from app.services.crypto import decrypt_secret, encrypt_secret


def test_encrypted_password_round_trip_is_not_plaintext() -> None:
    key = Fernet.generate_key().decode()

    token = encrypt_secret("isp-password", key)

    assert token != "isp-password"
    assert decrypt_secret(token, key) == "isp-password"
