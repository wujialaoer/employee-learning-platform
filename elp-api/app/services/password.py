from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_password_hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        return _password_hasher.verify(encoded_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


def password_policy_error(password: str) -> str | None:
    if not 8 <= len(password) <= 64:
        return "Password must be between 8 and 64 characters"
    if not any(character.isalpha() for character in password):
        return "Password must contain at least one letter"
    if not any(character.isdigit() for character in password):
        return "Password must contain at least one digit"
    return None
