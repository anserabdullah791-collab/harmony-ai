"""
WebAuthn — the phone's own fingerprint sensor, verified properly.

This exists because the speaker model cannot run on the phone and the MFCC
fallback is too weak to be a lock. Rather than ship a weak lock, phone mode uses
the hardware that is already there and already trusted: the fingerprint reader,
through Android's platform authenticator.

The verification here is real, not a checkbox:

  * The challenge is 32 random bytes, single use, two minutes.
  * The client's origin must match this server's origin exactly.
  * The rpIdHash inside the authenticator data must equal SHA-256 of "localhost",
    which is what stops a credential being replayed against another site.
  * The user-verified flag must be set, which is what proves a finger was
    actually presented rather than a device PIN typed.
  * The signature must verify as ECDSA P-256 over the authenticator data and the
    hashed client data. A wrong key fails.
  * The signature counter must not go backwards, which catches a cloned
    authenticator.

What is deliberately not implemented: attestation chain validation. It would
prove which model of phone he has, which adds nothing here, because the
credential is enrolled by him on his own device and the trust decision is his.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.exceptions import InvalidSignature

from . import load_credentials, save_credentials

RP_NAME = "Harmony"
RP_ID = "localhost"
CHALLENGE_TTL = 120
ORIGIN = "http://localhost:8420"

_lock = threading.RLock()
_challenges: Dict[str, float] = {}


# --------------------------------------------------------------------------
# A minimal CBOR decoder
# --------------------------------------------------------------------------

def cbor_decode(data: bytes) -> Any:
    """
    Decode the subset of CBOR WebAuthn actually uses.

    WebAuthn hands back a CBOR map for the attestation object and another for the
    COSE key. Pulling in a dependency for that is not worth it, and a hand-rolled
    decoder that only accepts the shapes expected is easier to reason about than
    a general one.
    """
    value, offset = _cbor_item(data, 0)
    return value


def _cbor_item(data: bytes, offset: int) -> Tuple[Any, int]:
    if offset >= len(data):
        raise ValueError("CBOR ended early.")

    initial = data[offset]
    offset += 1
    major, info = initial >> 5, initial & 0x1F

    if info < 24:
        length = info
    elif info == 24:
        length = data[offset]
        offset += 1
    elif info == 25:
        length = struct.unpack(">H", data[offset:offset + 2])[0]
        offset += 2
    elif info == 26:
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        offset += 4
    elif info == 27:
        length = struct.unpack(">Q", data[offset:offset + 8])[0]
        offset += 8
    else:
        raise ValueError(f"Unsupported CBOR length marker {info}.")

    if major == 0:
        return length, offset
    if major == 1:
        return -1 - length, offset

    if major == 2:
        return data[offset:offset + length], offset + length
    if major == 3:
        return data[offset:offset + length].decode("utf-8"), offset + length

    if major == 4:
        out = []
        for _ in range(length):
            item, offset = _cbor_item(data, offset)
            out.append(item)
        return out, offset

    if major == 5:
        out: Dict[Any, Any] = {}
        for _ in range(length):
            key, offset = _cbor_item(data, offset)
            val, offset = _cbor_item(data, offset)
            out[key] = val
        return out, offset

    if major == 6:
        # Tags carry no meaning here; decode the value inside and drop the tag.
        return _cbor_item(data, offset)

    if major == 7:
        if info == 20:
            return False, offset
        if info == 21:
            return True, offset
        if info == 22:
            return None, offset
        raise ValueError(f"Unsupported CBOR simple value {info}.")

    raise ValueError(f"Unsupported CBOR major type {major}.")


# --------------------------------------------------------------------------
# COSE key to a usable public key
# --------------------------------------------------------------------------

def cose_to_public_key(cose: Dict[int, Any]) -> ec.EllipticCurvePublicKey:
    """
    Turn a COSE_Key into a cryptography public key.

    Only ES256 with P-256 is accepted. Android's platform authenticator produces
    exactly that, and accepting more algorithms here would mean accepting keys
    this file cannot verify.
    """
    if cose.get(1) != 2:
        raise ValueError("Not an EC2 key.")
    if cose.get(3) != -7:
        raise ValueError("Not ES256.")
    if cose.get(-1) != 1:
        raise ValueError("Not P-256.")

    x = cose.get(-2)
    y = cose.get(-3)
    if not isinstance(x, bytes) or not isinstance(y, bytes):
        raise ValueError("Key is missing its coordinates.")

    numbers = ec.EllipticCurvePublicNumbers(
        int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1())
    return numbers.public_key()


# --------------------------------------------------------------------------
# Parsing the authenticator data
# --------------------------------------------------------------------------

def parse_auth_data(auth_data: bytes) -> Dict[str, Any]:
    """
    Split authenticator data into its parts.

    Layout: rpIdHash(32) | flags(1) | signCount(4) | [credential] | [extensions]
    """
    if len(auth_data) < 37:
        raise ValueError("Authenticator data is too short.")

    rp_id_hash = auth_data[:32]
    flags = auth_data[32]
    sign_count = struct.unpack(">I", auth_data[33:37])[0]

    out: Dict[str, Any] = {
        "rp_id_hash": rp_id_hash,
        "user_present": bool(flags & 0x01),
        "user_verified": bool(flags & 0x04),
        "sign_count": sign_count,
        "credential_id": None,
        "public_key": None,
    }

    if flags & 0x40:
        offset = 37 + 16  # aaguid
        if len(auth_data) < offset + 2:
            raise ValueError("Attested credential data is truncated.")
        cred_len = struct.unpack(">H", auth_data[offset:offset + 2])[0]
        offset += 2
        out["credential_id"] = auth_data[offset:offset + cred_len]
        offset += cred_len
        cose = cbor_decode(auth_data[offset:])
        out["public_key"] = cose_to_public_key(cose)

    return out


# --------------------------------------------------------------------------
# Challenges
# --------------------------------------------------------------------------

def issue_challenge(purpose: str) -> str:
    """One live challenge per purpose. A second request replaces the first."""
    value = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
    with _lock:
        _challenges[purpose] = time.time()
        _challenges[f"{purpose}:value"] = value
    return value


def _take_challenge(purpose: str, client_data_json: str) -> bytes:
    with _lock:
        issued = _challenges.get(purpose)
        expected = _challenges.get(f"{purpose}:value")

    if not issued or not expected:
        raise ValueError("No challenge was issued.")
    if time.time() - float(issued) > CHALLENGE_TTL:
        raise ValueError("That challenge expired. Ask again.")

    try:
        raw = base64.urlsafe_b64decode(client_data_json + "===")
        client = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Client data is not readable.") from exc

    if client.get("type") not in (purpose,):
        raise ValueError(f"Wrong ceremony type: {client.get('type')}.")
    if client.get("challenge") != expected:
        raise ValueError("Challenge does not match.")
    if client.get("origin") != ORIGIN:
        raise ValueError(f"Origin {client.get('origin')} is not {ORIGIN}.")

    with _lock:
        _challenges.pop(purpose, None)
        _challenges.pop(f"{purpose}:value", None)

    return hashlib.sha256(raw).digest()


# --------------------------------------------------------------------------
# Registration
# --------------------------------------------------------------------------

def begin_registration(name: str = "Abdullah") -> Dict[str, Any]:
    challenge = issue_challenge("webauthn.create")
    user_id = base64.urlsafe_b64encode(
        hashlib.sha256((name or "owner").encode()).digest()[:16]).decode().rstrip("=")

    return {
        "publicKey": {
            "challenge": challenge,
            "rp": {"name": RP_NAME, "id": RP_ID},
            "user": {"id": user_id, "name": name or "owner",
                     "displayName": name or "Owner"},
            "pubKeyCredParams": [{"type": "public-key", "alg": -7}],
            "timeout": CHALLENGE_TTL * 1000,
            "authenticatorSelection": {
                "authenticatorAttachment": "platform",
                "userVerification": "required",
                "residentKey": "preferred",
            },
            "attestation": "none",
        }
    }


def finish_registration(credential: Dict[str, Any]) -> Dict[str, Any]:
    """Verify the attestation and store the credential's public key."""
    try:
        client_hash = _take_challenge("webauthn.create",
                                      credential.get("clientDataJSON", ""))
        attestation = cbor_decode(
            _b64(credential.get("attestationObject", "")))
        auth = parse_auth_data(attestation["authData"])
    except (ValueError, KeyError) as exc:
        return {"ok": False, "message": str(exc)}

    if auth["rp_id_hash"] != hashlib.sha256(RP_ID.encode()).digest():
        return {"ok": False, "message": "That credential was made for another site."}
    if not auth["user_verified"]:
        return {"ok": False, "message": "The fingerprint was not actually verified."}
    if auth["public_key"] is None:
        return {"ok": False, "message": "No public key came back."}

    del client_hash  # the challenge match is the check; the hash is unused here

    cred_id = auth["credential_id"]
    store = load_credentials()
    store["credentials"] = [c for c in store.get("credentials", [])
                            if c.get("id") != _b64e(cred_id)]
    store["credentials"].append({
        "id": _b64e(cred_id),
        "public_key": _b64e(_public_key_der(auth["public_key"])),
        "sign_count": auth["sign_count"],
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    })
    save_credentials(store)

    from ..security.audit import audit

    audit.record("phone_enroll", detail="fingerprint credential enrolled", ok=True)
    return {"ok": True, "message": "Fingerprint enrolled. She will ask for it from now on."}


# --------------------------------------------------------------------------
# Assertion
# --------------------------------------------------------------------------

def begin_assertion() -> Dict[str, Any]:
    store = load_credentials()
    ids = [c["id"] for c in store.get("credentials", [])]
    if not ids:
        return {"ok": False, "message": "No fingerprint enrolled yet."}

    challenge = issue_challenge("webauthn.get")
    return {
        "ok": True,
        "publicKey": {
            "challenge": challenge,
            "rpId": RP_ID,
            "timeout": CHALLENGE_TTL * 1000,
            "userVerification": "required",
            "allowCredentials": [{"type": "public-key", "id": i} for i in ids],
        },
    }


def finish_assertion(assertion: Dict[str, Any]) -> Dict[str, Any]:
    """Verify the signature, the flags, the counter, and then unlock her."""
    try:
        client_hash = _take_challenge("webauthn.get",
                                      assertion.get("clientDataJSON", ""))
        auth_data = _b64(assertion.get("authenticatorData", ""))
        signature = _b64(assertion.get("signature", ""))
        auth = parse_auth_data(auth_data)
    except (ValueError, KeyError) as exc:
        return {"ok": False, "message": str(exc)}

    if auth["rp_id_hash"] != hashlib.sha256(RP_ID.encode()).digest():
        return {"ok": False, "message": "That fingerprint was not made for this site."}
    if not auth["user_verified"]:
        return {"ok": False, "message": "Fingerprint not verified."}
    if not auth["user_present"]:
        return {"ok": False, "message": "No user present."}

    cred_id = _b64e(_b64(assertion.get("rawId") or assertion.get("id") or ""))
    store = load_credentials()
    entry = next((c for c in store.get("credentials", [])
                  if c.get("id") == cred_id), None)
    if not entry:
        return {"ok": False, "message": "That fingerprint is not enrolled."}

    public_key = _load_public_key(entry["public_key"])
    signed = auth_data + client_hash

    try:
        _verify_es256(public_key, signature, signed)
    except InvalidSignature:
        from ..security.audit import audit

        audit.record("phone_unlock", detail="bad signature", ok=False)
        return {"ok": False, "message": "Signature did not verify."}

    # Counter replay protection. Some authenticators report 0 forever, so a
    # value of 0 is treated as "not implemented" rather than "went backwards".
    previous = int(entry.get("sign_count") or 0)
    if auth["sign_count"] and previous and auth["sign_count"] <= previous:
        return {"ok": False, "message": "That fingerprint was replayed."}

    entry["sign_count"] = auth["sign_count"] or previous
    entry["last_used"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    save_credentials(store)

    from ..security.audit import audit

    audit.record("phone_unlock", detail="fingerprint verified", ok=True)
    return {"ok": True, "message": "Unlocked.", "score": 1.0, "threshold": 1.0}


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _b64(value: str) -> bytes:
    if isinstance(value, bytes):
        return value
    if not value:
        raise ValueError("Empty field.")
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded)
    except Exception:
        return base64.b64decode(padded)


def _b64e(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _public_key_der(key: ec.EllipticCurvePublicKey) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def _load_public_key(encoded: str) -> ec.EllipticCurvePublicKey:
    from cryptography.hazmat.primitives import serialization

    return serialization.load_der_public_key(_b64(encoded))


def _verify_es256(key: ec.EllipticCurvePublicKey, signature: bytes, data: bytes) -> None:
    """
    Verify a DER-encoded ECDSA signature over SHA-256.

    WebAuthn signatures are already DER, so they go straight in. Some clients
    send raw r||s, which is 64 bytes; that is converted so a correct signature is
    not rejected for being encoded differently.
    """
    if len(signature) == 64:
        r = int.from_bytes(signature[:32], "big")
        s = int.from_bytes(signature[32:], "big")
        signature = encode_dss_signature(r, s)

    key.verify(signature, data, ec.ECDSA(hashes.SHA256()))
