from anthropic import Anthropic

from odoo import _, api, models
from odoo.exceptions import UserError

GATEWAY = "https://odoo.ordomatics.com/ai/anthropic"
# Providers a company may give its own key: embeddings only, nothing that answers.
OWN_KEY_SERVICES = ("nomic",)
LOCKED_FIELDS = {"api_key", "api_base", "service"}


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
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            locked = set(vals) & (LOCKED_FIELDS | {"active"})
            for provider in self:
                own_key = provider.service in OWN_KEY_SERVICES and vals.get("service", provider.service) in OWN_KEY_SERVICES
                if (provider.service == "ordomatics" and locked) or (not own_key and locked - {"active"}):
                    raise UserError(_("The AI that answers here is Ordomatics AI, set up by Ordomatics."))
        return super().write(vals)

    def unlink(self):
        if not self.env.su and self.filtered(lambda provider: provider.service == "ordomatics"):
            raise UserError(_("The AI that answers here is Ordomatics AI, set up by Ordomatics."))
        return super().unlink()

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
        return self.anthropic_models(model_id=model_id)


class MailMessage(models.Model):
    _inherit = "mail.message"

    def ordomatics_format_message(self, *args, **kwargs):
        return self.anthropic_format_message(*args, **kwargs)
