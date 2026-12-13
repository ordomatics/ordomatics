from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOrdomaticsProvider(TransactionCase):
    def _provider(self, **values):
        return self.env["llm.provider"].create(
            dict({"name": "Ordomatics AI", "service": "ordomatics", "api_key": "ordo_ai_x"}, **values))

    def test_it_calls_the_ordomatics_gateway_with_the_space_token(self):
        client = self._provider().client
        self.assertEqual(str(client.base_url).rstrip("/"), "https://odoo.ordomatics.com/ai/anthropic")
        self.assertEqual(client.api_key, "ordo_ai_x")

    def test_without_a_token_it_says_what_is_missing(self):
        with self.assertRaises(UserError):
            self._provider(api_key=False).client

    def test_a_chat_goes_through_the_anthropic_implementation(self):
        provider = self._provider()
        model = self.env["llm.model"].create(
            {"name": "claude-sonnet-5-5", "provider_id": provider.id, "model_use": "chat"})
        sent = {}
        with patch.object(type(provider), "_anthropic_process_response",
                          lambda self, params: sent.update(params) or {"content": "ok"}):
            answer = model.chat(self.env["mail.message"])
        self.assertEqual(answer, {"content": "ok"})
        self.assertEqual(sent["model"], "claude-sonnet-5-5")
