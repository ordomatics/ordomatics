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


@tagged("post_install", "-at_install")
class TestOrdomaticsProviderLock(TransactionCase):
    """A space's administrator can't swap the AI we sell for one with their own key."""

    def setUp(self):
        super().setUp()
        Provider = self.env["llm.provider"]
        self.ours = Provider.create({"name": "Ordomatics AI", "service": "ordomatics", "api_key": "ordo_ai_x",
                                     "api_base": "https://odoo.ordomatics.com/ai/anthropic"})
        self.anthropic = Provider.create({"name": "Anthropic", "service": "anthropic"})
        self.nomic = Provider.create({"name": "Nomic", "service": "nomic"})
        self.admin = self.env.ref("base.user_admin")

    def as_admin(self, record):
        return record.with_user(self.admin)

    def test_the_ordomatics_provider_cannot_be_changed_or_removed(self):
        for vals in ({"api_key": "ordo_ai_other"}, {"api_base": "https://elsewhere.test"},
                     {"service": "anthropic"}, {"active": False}):
            with self.assertRaises(UserError):
                self.as_admin(self.ours).write(vals)
        with self.assertRaises(UserError):
            self.as_admin(self.ours).unlink()
        self.as_admin(self.ours).write({"name": "Our AI"})

    def test_no_other_provider_that_answers_can_get_a_key_or_an_address(self):
        with self.assertRaises(UserError):
            self.as_admin(self.anthropic).write({"api_key": "sk-ant-own"})
        with self.assertRaises(UserError):
            self.as_admin(self.env["llm.provider"]).create(
                {"name": "OpenAI", "service": "openai", "api_key": "sk-own"})
        with self.assertRaises(UserError):
            self.as_admin(self.env["llm.provider"]).create({"name": "Mine", "service": "ordomatics"})
        with self.assertRaises(UserError):
            self.as_admin(self.nomic).write({"service": "anthropic", "api_key": "sk-ant-own"})

    def test_a_company_still_enters_its_own_embedding_key(self):
        self.as_admin(self.nomic).write({"api_key": "nk-own"})
        self.assertEqual(self.nomic.api_key, "nk-own")

    def test_ordomatics_itself_still_sets_the_token(self):
        self.ours.write({"api_key": "ordo_ai_rotated"})
        self.assertEqual(self.ours.api_key, "ordo_ai_rotated")
