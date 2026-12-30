import hashlib
import hmac

import requests

URL_PARAM = "ordomatics.api_url"     # the platform's /api/v1, shared by the *_ordomatics modules
TOKEN_PARAM = "whatsapp_ordomatics.token"
SIGNATURE_HEADER = "X-Ordomatics-Signature"


def gateway_settings(env):
    """The platform's address and this database's key, once Set up Ordomatics wrote them."""
    params = env["ir.config_parameter"].sudo()
    url, token = params.get_param(URL_PARAM), params.get_param(TOKEN_PARAM)
    return (url.rstrip("/"), token) if url and token else None


def expected_signature(token, body):
    """What the platform signs: HMAC-SHA256 of the body, keyed with the hash of this database's key
    (the platform keeps only that hash)."""
    key_hash = hashlib.sha256(token.encode()).hexdigest()
    return "sha256=" + hmac.new(key_hash.encode(), body, hashlib.sha256).hexdigest()


def signed_by_platform(env, body, given):
    """Whether the platform sent this body; False while the database isn't set up."""
    settings = gateway_settings(env)
    return bool(settings) and hmac.compare_digest((given or "").encode(),
                                                  expected_signature(settings[1], body).encode())


class Gateway:
    """Meta's Graph API through the platform: its address, this database's key. The platform
    adds Meta's token and checks every id is this project's own."""

    def __init__(self, url, token):
        url = url.rstrip("/")
        self.graph_base = "%s/whatsapp/graph" % url
        self.media_base = "%s/whatsapp/media" % url
        self.numbers_url = "%s/whatsapp/numbers" % url
        self.session = requests.Session()
        self.session.headers["Authorization"] = "Bearer %s" % token

    @classmethod
    def from_env(cls, env):
        settings = gateway_settings(env)
        return settings and cls(*settings)

    def request(self, method, path, timeout=30, **kwargs):
        return self.session.request(method, "%s/%s" % (self.graph_base, path.lstrip("/")), timeout=timeout, **kwargs)

    def media(self, media_id, timeout=60):
        """A media a contact sent: the platform fetches it from Meta and passes it on."""
        return self.session.get("%s/%s" % (self.media_base, media_id), timeout=timeout)

    def numbers(self, timeout=30):
        """The numbers the platform gave this project."""
        return self.session.get(self.numbers_url, timeout=timeout)
