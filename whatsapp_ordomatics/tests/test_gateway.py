import hashlib
import hmac
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged

from ..tools.gateway import SIGNATURE_HEADER, Gateway, expected_signature, signed_by_platform

SESSION = "odoo.addons.whatsapp_ordomatics.tools.gateway.requests.Session.request"


@tagged("post_install", "-at_install")
class TestGateway(TransactionCase):
    def _set_up(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("ordomatics.api_url", "https://platform.test/api/v1")
        params.set_param("whatsapp_ordomatics.token", "ordo_ai_space")

    def test_nothing_until_set_up(self):
        self.assertFalse(Gateway.from_env(self.env))
        self.assertFalse(signed_by_platform(self.env, b"{}", expected_signature("ordo_ai_space", b"{}")))

    def test_graph_calls_go_to_the_gateway_with_the_databases_key(self):
        self._set_up()
        with patch(SESSION) as request:
            Gateway.from_env(self.env).request("POST", "111/messages", json={"to": "1"})
        method, url = request.call_args.args
        self.assertEqual((method, url), ("POST", "https://platform.test/api/v1/whatsapp/graph/111/messages"))
        self.assertEqual(Gateway.from_env(self.env).session.headers["Authorization"], "Bearer ordo_ai_space")

    def test_media_come_from_the_gateway(self):
        self._set_up()
        with patch("odoo.addons.whatsapp_ordomatics.tools.gateway.requests.Session.get") as get:
            Gateway.from_env(self.env).media("5001")
        self.assertEqual(get.call_args.args[0], "https://platform.test/api/v1/whatsapp/media/5001")
        with patch("odoo.addons.whatsapp_ordomatics.tools.gateway.requests.Session.get") as get:
            Gateway.from_env(self.env).numbers()
        self.assertEqual(get.call_args.args[0], "https://platform.test/api/v1/whatsapp/numbers")

    def test_only_what_the_platform_signed_with_this_databases_key(self):
        self._set_up()
        body = b'{"entry": []}'
        # The platform's side: HMAC keyed with the key's hash, which is all it keeps.
        key_hash = hashlib.sha256(b"ordo_ai_space").hexdigest().encode()
        signature = "sha256=" + hmac.new(key_hash, body, hashlib.sha256).hexdigest()
        self.assertTrue(signed_by_platform(self.env, body, signature))
        self.assertFalse(signed_by_platform(self.env, body + b" ", signature))
        self.assertFalse(signed_by_platform(self.env, body, expected_signature("another_key", body)))
        self.assertFalse(signed_by_platform(self.env, body, None))
        self.assertEqual(SIGNATURE_HEADER, "X-Ordomatics-Signature")
