"""Web Push, done by hand so it needs nothing beyond `cryptography` and `requests`.

This is how the rest timer reaches a locked phone: the server sends a push message at the end of the rest,
and the phone's push service (Apple, Google or Mozilla) wakes the app's service worker to show a notification.

  - VAPID (RFC 8292) proves the messages come from this server. Its key is made once and kept in the settings table.
  - The message is encrypted for the phone (RFC 8291, "aes128gcm" from RFC 8188), so the push service can't read it.
"""
import base64
import hashlib
import hmac
import json
import os
import struct
import time
from urllib.parse import urlparse

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Only send to the real push services, so the server can't be pointed at anything else.
PUSH_HOSTS = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
CONTACT = "https://github.com/finlaygk189/Kintore"


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text):
    text = text.strip()
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def new_private_key_pem():
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()


def _load(pem):
    return serialization.load_pem_private_key(pem.encode(), password=None)


def _raw_public(key):
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def public_key(pem):
    """The key the browser needs to subscribe (applicationServerKey)."""
    return b64(_raw_public(_load(pem)))


def allowed_endpoint(url):
    try:
        u = urlparse(url)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in PUSH_HOSTS)


def _vapid_header(pem, endpoint):
    key = _load(pem)
    u = urlparse(endpoint)
    head = b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = b64(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": CONTACT},
                            separators=(",", ":")).encode())
    signing = f"{head}.{claims}".encode()
    r, s = decode_dss_signature(key.sign(signing, ec.ECDSA(hashes.SHA256())))
    sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"vapid t={head}.{claims}.{b64(sig)}, k={b64(_raw_public(key))}"


def _hkdf(salt, ikm, info, length):
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:length]


def encrypt(payload, p256dh, auth, salt=None, server_key=None):
    """Encrypt a message for one browser subscription (RFC 8291). Returns the request body."""
    ua_public = unb64(p256dh)
    auth_secret = unb64(auth)
    server_key = server_key or ec.generate_private_key(ec.SECP256R1())
    as_public = _raw_public(server_key)
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    shared = server_key.exchange(ec.ECDH(), ua_key)
    ikm = _hkdf(auth_secret, shared, b"WebPush: info\x00" + ua_public + as_public, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    record = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)  # \x02: this is the last (only) record
    return salt + struct.pack(">IB", 4096, len(as_public)) + as_public + record


def send(pem, sub, data, ttl=120):
    """Send one message. Returns the HTTP status; 404 or 410 means the subscription has gone."""
    body = encrypt(json.dumps(data).encode(), sub["p256dh"], sub["auth"])
    res = requests.post(sub["endpoint"], data=body, timeout=10, headers={
        "Authorization": _vapid_header(pem, sub["endpoint"]),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(ttl),       # a rest-over message is no use later than this
        "Urgency": "high",     # deliver now, even to a phone saving battery
    })
    return res.status_code
