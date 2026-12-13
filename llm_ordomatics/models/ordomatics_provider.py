from anthropic import Anthropic

from odoo import _, api, models
from odoo.exceptions import UserError

GATEWAY = "https://odoo.ordomatics.com/ai/anthropic"


class LLMProvider(models.Model):
    """Claude through the Ordomatics gateway: Anthropic's own protocol, our address, the space's token."""

    _inherit = "llm.provider"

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
