"""Moodle LTI 1.1 launch validation and short-lived tool sessions."""

import base64
import hmac
from http.cookies import CookieError, SimpleCookie
import os
import secrets
from threading import Lock
from time import time
from urllib.parse import parse_qsl, quote, urlsplit


LAUNCH_PATH = "/lti/launch"
COOKIE = "__Secure-praktikum-lti"
LAUNCH_WINDOW = 300
SESSION_SECONDS = 3600


def signature(parameters, launch_url, secret):
    encoded = sorted(
        (quote(key, safe=""), quote(value, safe=""))
        for key, value in parameters if key != "oauth_signature"
    )
    normalized = "&".join(f"{key}={value}" for key, value in encoded)
    message = "&".join(quote(part, safe="") for part in ("POST", launch_url, normalized))
    digest = hmac.digest(f"{quote(secret, safe='')}&".encode(), message.encode(), "sha1")
    return base64.b64encode(digest).decode()


class LtiTool:
    def __init__(self, origin, key, secret, context_id):
        self.origin = origin
        self.key = key
        self.secret = secret
        self.context_id = context_id
        self.nonces = {}
        self.sessions = {}
        self.lock = Lock()

    @classmethod
    def from_env(cls):
        names = ("LTI_PUBLIC_ORIGIN", "LTI_CONSUMER_KEY", "LTI_SHARED_SECRET", "LTI_CONTEXT_ID")
        origin, key, secret, context_id = values = [os.environ.get(name, "") for name in names]
        if not any(values):
            return None
        if not all(values):
            raise ValueError(f"Configure all of {', '.join(names)}")
        url = urlsplit(origin)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.netloc != url.netloc.lower() or url.port == 443
                or origin != f"https://{url.netloc}"):
            raise ValueError("LTI_PUBLIC_ORIGIN must be a canonical HTTPS origin without a path")
        return cls(origin, key, secret, context_id)

    def launch(self, body):
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True,
                          strict_parsing=True, errors="strict", max_num_fields=100)
        fields = dict(pairs)
        now = int(time())
        timestamp = int(fields.get("oauth_timestamp", "0"))
        if (
            len(fields) != len(pairs)
            or fields.get("oauth_consumer_key") != self.key
            or fields.get("oauth_signature_method") != "HMAC-SHA1"
            or fields.get("oauth_version", "1.0") != "1.0"
            or not fields.get("oauth_nonce")
            or abs(now - timestamp) > LAUNCH_WINDOW
            or fields.get("lti_version") != "LTI-1p0"
            or fields.get("lti_message_type") != "basic-lti-launch-request"
            or fields.get("context_id") != self.context_id
            or not fields.get("resource_link_id")
        ):
            raise ValueError("Invalid LTI launch")
        expected = signature(pairs, self.origin + LAUNCH_PATH, self.secret)
        if not hmac.compare_digest(expected.encode(), fields.get("oauth_signature", "").encode()):
            raise ValueError("Invalid LTI signature")

        with self.lock:
            self.nonces = {key: expiry for key, expiry in self.nonces.items() if expiry >= now}
            self.sessions = {key: expiry for key, expiry in self.sessions.items() if expiry > now}
            nonce = fields["oauth_nonce"]
            if nonce in self.nonces:
                raise ValueError("Repeated LTI launch")
            token = secrets.token_urlsafe(32)
            self.nonces[nonce] = timestamp + LAUNCH_WINDOW
            self.sessions[token] = now + SESSION_SECONDS
        return token

    def has_session(self, header):
        try:
            cookie = SimpleCookie(header).get(COOKIE)
        except CookieError:
            return False
        return cookie is not None and self.sessions.get(cookie.value, 0) > time()
