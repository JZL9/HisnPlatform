import base64
import binascii
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

VERSION = b"v1"
ASSOCIATED_DATA = b"hisn.provider-credentials"


class CredentialsUnavailable(Exception):
    pass


def _cipher():
    key = settings.CREDENTIALS_ENCRYPTION_KEY
    if not key:
        raise CredentialsUnavailable("CREDENTIALS_ENCRYPTION_KEY is not set")
    try:
        raw = base64.urlsafe_b64decode(key.encode())
    except (binascii.Error, ValueError) as error:
        raise CredentialsUnavailable("CREDENTIALS_ENCRYPTION_KEY is not valid base64") from error
    if len(raw) != 32:
        raise CredentialsUnavailable("CREDENTIALS_ENCRYPTION_KEY must decode to 32 bytes")
    return AESGCM(raw)


def generate_key():
    return base64.urlsafe_b64encode(AESGCM.generate_key(bit_length=256)).decode()


def is_configured():
    try:
        _cipher()
    except CredentialsUnavailable:
        return False
    return True


def encrypt(data):
    nonce = os.urandom(12)
    sealed = _cipher().encrypt(nonce, json.dumps(data).encode(), ASSOCIATED_DATA)
    return (VERSION + b"." + base64.urlsafe_b64encode(nonce + sealed)).decode()


def decrypt(token):
    if not token:
        raise CredentialsUnavailable("no stored credentials")
    try:
        version, payload = token.encode().split(b".", 1)
        if version != VERSION:
            raise ValueError("version")
        blob = base64.urlsafe_b64decode(payload)
        plain = _cipher().decrypt(blob[:12], blob[12:], ASSOCIATED_DATA)
    except (InvalidTag, ValueError, binascii.Error) as error:
        raise CredentialsUnavailable("stored credentials cannot be decrypted") from error
    return json.loads(plain)
