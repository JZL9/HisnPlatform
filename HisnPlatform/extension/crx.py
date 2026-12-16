import os
import struct
from hashlib import sha256

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


def load_signing_key(path, *, create=False):
    try:
        pem = path.read_bytes()
    except FileNotFoundError:
        if not create:
            raise
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(pem)
        return key

    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("The extension signing key must be an RSA private key.")
    return key


def _varint(value):
    encoded = bytearray()
    while value >= 128:
        encoded.append((value & 127) | 128)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def _bytes_field(number, data):
    # Wire type 2 encodes a length-delimited Protocol Buffers field.
    return _varint((number << 3) | 2) + _varint(len(data)) + data


def sign_archive(archive, key):
    public_key = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    signed_data = _bytes_field(1, sha256(public_key).digest()[:16])
    signed_payload = b"CRX3 SignedData\0" + struct.pack("<I", len(signed_data)) + signed_data + archive
    signature = key.sign(signed_payload, padding.PKCS1v15(), hashes.SHA256())

    # The CRX3 header stores the RSA proof in field 2 and SignedData in field 10000.
    proof = _bytes_field(1, public_key) + _bytes_field(2, signature)
    header = _bytes_field(2, proof) + _bytes_field(10000, signed_data)
    return struct.pack("<4sII", b"Cr24", 3, len(header)) + header + archive
