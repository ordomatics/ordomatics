from anthropic import Anthropic
import io
import requests

from odoo import _, api, models
from odoo.exceptions import UserError

GATEWAY = "https://odoo.ordomatics.com/ai/anthropic"
TOKEN_PREFIX = "ordo_ai_"
# Providers a company may give its own key: embeddings only, nothing that answers.
OWN_KEY_SERVICES = ("nomic",)
LOCKED_FIELDS = {"api_key", "api_base", "service"}
TRANSCRIPTION_MODELS = ("gpt-4o-transcribe", "gpt-4o-mini-transcribe", "oolel-speech-v1-transcription")
ORDOMATICS_TRANSCRIPTION_INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "attachment_ids": {"type": "array", "items": {"type": "integer"},
                           "description": "Attachment IDs of audio files to transcribe"},
        "prompt": {"type": "string", "description": "Optional prompt to guide transcription"},
        "language": {"type": "string", "description": "Optional ISO-639-1 language hint"},
    },
    "required": ["attachment_ids"],
    "additionalProperties": False,
}
ORDOMATICS_TRANSCRIPTION_OUTPUT_SCHEMA = {
    "type": "array",
    "items": {"type": "object", "properties": {
        "attachment_id": {"type": "integer"}, "attachment_name": {"type": "string"},
        "mimetype": {"type": "string"}, "provider": {"type": "string"},
        "model": {"type": "string"}, "language": {"type": ["string", "null"]},
        "duration": {"type": ["number", "null"]}, "transcript": {"type": "string"},
        "error": {"type": "string"},
    }, "additionalProperties": True},
}


def _transcription_url(api_base=None):
    return (api_base or GATEWAY).rstrip("/").removesuffix("/anthropic") + "/openai/v1/audio/transcriptions"


class LLMProvider(models.Model):
    """Claude through the Ordomatics gateway: Anthropic's own protocol, our address, the space's token."""

    _inherit = "llm.provider"

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                if vals.get("service") == "ordomatics" or (
                        vals.get("service") not in OWN_KEY_SERVICES and LOCKED_FIELDS & {
                            key for key in ("api_key", "api_base") if vals.get(key)}):
                    raise UserError(_("The AI that answers here is Ordomatics AI, set up by Ordomatics."))
        providers = super().create(vals_list)
        providers.filtered(lambda provider: provider.service == "ordomatics")._ordomatics_ensure_transcription_models()
        return providers

    def write(self, vals):
        if not self.env.su:
            locked = set(vals) & (LOCKED_FIELDS | {"active"})
            for provider in self:
                own_key = provider.service in OWN_KEY_SERVICES and vals.get("service", provider.service) in OWN_KEY_SERVICES
                if (provider.service == "ordomatics" and locked) or (not own_key and locked - {"active"}):
                    raise UserError(_("The AI that answers here is Ordomatics AI, set up by Ordomatics."))
            if vals.get("api_key") and "api_base" not in vals:
                # A company's own Nomic key goes to Nomic, not to the gateway our token used.
                ours = self.filtered(lambda p: p.service == "nomic" and (p.api_key or "").startswith(TOKEN_PREFIX))
                if ours:
                    super(LLMProvider, ours).write(dict(vals, api_base=False))
                    self -= ours
        return super().write(vals)

    def unlink(self):
        if not self.env.su and self.filtered(lambda provider: provider.service == "ordomatics"):
            raise UserError(_("The AI that answers here is Ordomatics AI, set up by Ordomatics."))
        return super().unlink()

    @api.model
    def _ordomatics_setup_embeddings(self, token, api_base):
        """Document search through the gateway too, unless the company entered its own Nomic key."""
        provider = self.sudo().search([("service", "=", "nomic")], limit=1)
        # An llm_nomic without an address of its own would send our token to Nomic.
        if not provider or not hasattr(provider, "_nomic_embedding_url"):
            return False
        if provider.api_key and not provider.api_key.startswith(TOKEN_PREFIX):
            return False
        provider.write({"api_key": token, "api_base": api_base, "active": True})
        return True

    def _ordomatics_ensure_transcription_models(self):
        Model = self.env["llm.model"].sudo()
        for provider in self.sudo().filtered(lambda record: record.service == "ordomatics"):
            for name in TRANSCRIPTION_MODELS:
                if not Model.search_count([("provider_id", "=", provider.id), ("name", "=", name)]):
                    Model.create({"name": name, "provider_id": provider.id, "model_use": "transcription"})

    @api.model
    def _get_available_services(self):
        return super()._get_available_services() + [("ordomatics", "Ordomatics AI")]

    def ordomatics_get_client(self):
        self.ensure_one()
        if not self.api_key:
            raise UserError(_("Ordomatics AI needs the token Ordomatics set up for this space."))
        return Anthropic(api_key=self.api_key, base_url=self.api_base or GATEWAY)

    def ordomatics_normalize_prepend_messages(self, prepend_messages):
        return self.anthropic_normalize_prepend_messages(prepend_messages)

    def ordomatics_chat(self, messages, model=None, stream=False, tools=None,
                        prepend_messages=None, **kwargs):
        return self.anthropic_chat(messages, model=model, stream=stream, tools=tools,
                                   prepend_messages=prepend_messages, **kwargs)

    def ordomatics_format_tools(self, tools):
        return self.anthropic_format_tools(tools)

    def ordomatics_format_messages(self, messages, system_prompt=None, model=None):
        return self.anthropic_format_messages(messages, system_prompt=system_prompt, model=model)

    def ordomatics_models(self, model_id=None):
        if not model_id or model_id not in TRANSCRIPTION_MODELS:
            yield from self.anthropic_models(model_id=model_id)
        if not model_id or model_id in TRANSCRIPTION_MODELS:
            for name in TRANSCRIPTION_MODELS:
                if not model_id or name == model_id:
                    yield {"name": name, "details": {"id": name, "display_name": name,
                            "capabilities": ["transcription"]}}

    def ordomatics_get_default_transcription_model(self):
        return "gpt-4o-mini-transcribe"

    def ordomatics_should_generate_transcription_schema(self, model_record):
        details = model_record.details or {}
        return model_record.model_use == "transcription" and not details.get("input_schema")

    def ordomatics_generate_transcription_schema(self, model_record):
        details = dict(model_record.details or {})
        details["input_schema"] = ORDOMATICS_TRANSCRIPTION_INPUT_SCHEMA
        details["output_schema"] = ORDOMATICS_TRANSCRIPTION_OUTPUT_SCHEMA
        model_record.write({"details": details})

    def ordomatics_transcribe_audio(self, data, filename, mimetype, model=None, model_name=None,
                                    prompt=None, language=None, **kwargs):
        self.ensure_one()
        if not self.api_key:
            raise UserError(_("Ordomatics AI needs the token Ordomatics set up for this space."))
        selected_model = model.name if model else model_name or self.ordomatics_get_default_transcription_model()
        fields = {"model": selected_model, "response_format": "json"}
        if prompt:
            fields["prompt"] = prompt
        if language:
            fields["language"] = language
        audio = io.BytesIO(data)
        audio.name = filename or "audio.bin"
        response = requests.post(_transcription_url(self.api_base),
                                 headers={"Authorization": f"Bearer {self.api_key}"},
                                 data=fields,
                                 files={"file": (audio.name, audio, mimetype or "application/octet-stream")},
                                 timeout=(10, 120))
        try:
            response.raise_for_status()
        except requests.HTTPError:
            try:
                message = response.json().get("error", {}).get("message") or response.json().get("message") or response.text
            except (ValueError, AttributeError):
                message = response.text
            if response.status_code == 402:
                raise UserError(_("AI credits are used up. %(message)s", message=message))
            raise UserError(_("Transcription failed (HTTP %(status)s): %(message)s",
                              status=response.status_code, message=message))
        result = response.json()
        return {"text": result.get("text", "") or "", "language": result.get("language") or None,
                "duration": result.get("duration") or None, "model": selected_model}


class MailMessage(models.Model):
    _inherit = "mail.message"

    def ordomatics_format_message(self, *args, **kwargs):
        return self.anthropic_format_message(*args, **kwargs)
