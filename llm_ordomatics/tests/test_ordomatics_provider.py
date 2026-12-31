from unittest.mock import patch
from types import SimpleNamespace
import importlib.util
from pathlib import Path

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
                          lambda self, params, *args, **kwargs: sent.update(params) or {"content": "ok"}):
            answer = model.chat(self.env["mail.message"])
        self.assertEqual(answer, {"content": "ok"})
        self.assertEqual(sent["model"], "claude-sonnet-5-5")

    def test_audio_transcription_uses_gateway_multipart_api(self):
        provider = self._provider()
        response = SimpleNamespace(status_code=200, json=lambda: {"text": "hello", "language": "en", "duration": 2.5},
                                   raise_for_status=lambda: None)
        with patch("odoo.addons.llm_ordomatics.models.ordomatics_provider.requests.post", return_value=response) as post:
            result = provider.transcribe_audio(b"audio", "clip.wav", "audio/wav", model_name="gpt-4o-transcribe",
                                               language="en", prompt="names")
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://odoo.ordomatics.com/ai/openai/v1/audio/transcriptions")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer ordo_ai_x")
        self.assertEqual(kwargs["data"], {"model": "gpt-4o-transcribe", "response_format": "json",
                                           "language": "en", "prompt": "names"})
        self.assertEqual(result, {"text": "hello", "language": "en", "duration": 2.5, "model": "gpt-4o-transcribe"})

    def test_audio_transcription_custom_base_and_optional_fields(self):
        provider = self._provider(api_base="https://custom.test/ai/anthropic")
        response = SimpleNamespace(status_code=200, json=lambda: {"text": "ok"}, raise_for_status=lambda: None)
        with patch("odoo.addons.llm_ordomatics.models.ordomatics_provider.requests.post", return_value=response) as post:
            provider.transcribe_audio(b"audio", "clip", "audio/wav")
        self.assertEqual(post.call_args.args[0], "https://custom.test/ai/openai/v1/audio/transcriptions")
        self.assertEqual(post.call_args.kwargs["data"], {"model": "gpt-4o-mini-transcribe", "response_format": "json"})

    def test_402_transcription_error_includes_gateway_message(self):
        response = SimpleNamespace(status_code=402, text="top up at /billing",
                                   json=lambda: {"error": {"message": "top up at /billing"}},
                                   raise_for_status=lambda: (_ for _ in ()).throw(__import__("requests").HTTPError()))
        with patch("odoo.addons.llm_ordomatics.models.ordomatics_provider.requests.post", return_value=response):
            with self.assertRaisesRegex(UserError, "top up at /billing"):
                self._provider().transcribe_audio(b"audio", "clip", "audio/wav")

    def test_creating_provider_ensures_transcription_models_idempotently(self):
        provider = self._provider()
        with patch.object(type(provider), "anthropic_models", lambda self, model_id=None: iter(())):
            listed = list(provider.ordomatics_models())
        names = {item["name"] for item in listed}
        expected = {"gpt-4o-transcribe", "gpt-4o-mini-transcribe", "oolel-speech-v1-transcription"}
        self.assertTrue(expected <= names)
        records = self.env["llm.model"].search([("provider_id", "=", provider.id), ("name", "in", list(expected))])
        self.assertEqual(len(records), 3)
        provider._ordomatics_ensure_transcription_models()
        provider._ordomatics_ensure_transcription_models()
        self.assertEqual(len(self.env["llm.model"].search(
            [("provider_id", "=", provider.id), ("name", "in", list(expected))])), 3)
        self.assertEqual(set(records.mapped("model_use")), {"transcription"})

    def test_post_migration_adds_missing_transcription_models(self):
        provider = self._provider()
        self.env["llm.model"].search([("provider_id", "=", provider.id)]).unlink()
        migration = Path(__file__).parents[1] / "migrations" / "18.0.2.0.0" / "post-migrate.py"
        spec = importlib.util.spec_from_file_location("ordomatics_post_migrate", migration)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "18.0.1.1.0")
        records = self.env["llm.model"].search([("provider_id", "=", provider.id)])
        self.assertEqual(set(records.mapped("name")), {"gpt-4o-transcribe", "gpt-4o-mini-transcribe",
                                                        "oolel-speech-v1-transcription"})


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


@tagged("post_install", "-at_install")
class TestOrdomaticsEmbeddings(TransactionCase):
    GATEWAY = "https://odoo.ordomatics.com/ai/nomic"

    def setUp(self):
        super().setUp()
        Provider = self.env["llm.provider"]
        self.nomic = Provider.search([("service", "=", "nomic")], limit=1) or Provider.create(
            {"name": "Nomic", "service": "nomic"})
        self.nomic.write({"api_key": False, "api_base": False})

    def _setup(self, token="ordo_ai_x"):
        return self.env["llm.provider"]._ordomatics_setup_embeddings(token, self.GATEWAY)

    def test_the_space_token_and_the_gateway_are_set_and_rotated(self):
        for token in ("ordo_ai_x", "ordo_ai_y"):
            self.assertTrue(self._setup(token))
            self.assertEqual((self.nomic.api_key, self.nomic.api_base), (token, self.GATEWAY))

    def test_a_companys_own_key_is_kept(self):
        self.nomic.api_key = "nk-own"
        self.assertFalse(self._setup())
        self.assertEqual((self.nomic.api_key, self.nomic.api_base), ("nk-own", False))

    def test_a_companys_own_key_goes_to_nomic_not_to_the_gateway(self):
        self._setup()
        self.nomic.with_user(self.env.ref("base.user_admin")).write({"api_key": "nk-own"})
        self.assertEqual((self.nomic.api_key, self.nomic.api_base), ("nk-own", False))

    def test_the_token_is_not_given_to_a_module_that_would_send_it_to_nomic(self):
        with patch("odoo.addons.llm_ordomatics.models.ordomatics_provider.hasattr", create=True, new=lambda record, name: name != "_nomic_embedding_url"):
            self.assertFalse(self._setup())
        self.assertFalse(self.nomic.api_key)
