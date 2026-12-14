import os

from cryptography.fernet import Fernet, InvalidToken


def _fernet():
    key = os.getenv('FERNET_KEY')
    if not key:
        raise RuntimeError('FERNET_KEY is required')
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise RuntimeError('FERNET_KEY is invalid') from exc

def encrypt_field(plaintext):
    return _fernet().encrypt(plaintext.encode('utf-8')).decode('ascii')

def decrypt_field(ciphertext):
    try:
        return _fernet().decrypt(ciphertext.encode('ascii')).decode('utf-8')
    except (InvalidToken, UnicodeError, ValueError) as exc:
        raise ValueError('Encrypted field could not be decrypted') from exc

def mask_value(value):
    if len(value) <= 4:
        return '*' * len(value)
    return value[:2] + '*' * (len(value) - 4) + value[-2:]
