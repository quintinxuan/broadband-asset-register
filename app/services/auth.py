import pyotp
from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()


def hash_password(value: str) -> str:
    return password_hash.hash(value)


def verify_password(value: str, stored_hash: str) -> bool:
    return password_hash.verify(value, stored_hash)


def verify_totp(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)
