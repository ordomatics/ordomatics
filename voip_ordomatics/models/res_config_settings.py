import requests

from odoo import _, _lt, api, fields, models
from odoo.exceptions import AccessError, UserError

from .voice import platform, settings

STATES = {"pending": _lt("code sent"), "verified": _lt("verified")}


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Loaded with the other settings: a compute is skipped when the page opens.
    ordomatics_voice = fields.Boolean(readonly=True)
    ordomatics_voice_number = fields.Char(
        string="Your phone number", help="With its country code. A code is sent to it, by SMS or in a call, to prove it is yours.")
    ordomatics_voice_code = fields.Char(string="Code received")
    ordomatics_voice_numbers = fields.Char(string="Registered numbers", readonly=True)

    def _ordomatics_voice_admin(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only an administrator manages calls."))

    @api.model
    def get_values(self):
        values = super().get_values()
        values["ordomatics_voice"] = bool(settings(self.env))
        if values["ordomatics_voice"] and self.env.user.has_group("base.group_system"):
            try:
                response = platform(self.env, "GET", "/voice/callerid", timeout=5)
                response.raise_for_status()
                numbers = response.json().get("numbers", [])
                # The number waiting for its code stays filled in, for Verify.
                pending = [n["number"] for n in numbers if n["state"] == "pending"]
                if pending:
                    values["ordomatics_voice_number"] = pending[0]
                values["ordomatics_voice_numbers"] = ", ".join(
                    "%s (%s)" % (n["number"], str(STATES.get(n["state"], n["state"]))) for n in numbers) \
                    or _("None yet: calls show Ordomatics' number.")
            except (requests.RequestException, ValueError):
                values["ordomatics_voice_numbers"] = _("Ordomatics could not be reached; try again later.")
        return values

    def _ordomatics_voice_post(self, body):
        self._ordomatics_voice_admin()
        try:
            response = platform(self.env, "POST", "/voice/callerid", body, timeout=15)
        except requests.RequestException:
            raise UserError(_("Ordomatics could not be reached; try again later."))
        if not response.ok:
            try:
                reason = response.json().get("error")
            except ValueError:
                reason = None
            raise UserError(reason or _("Ordomatics answered %s; try again later.", response.status_code))
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ordomatics_voice_send_code(self):
        self.ensure_one()
        return self._ordomatics_voice_post({"number": self.ordomatics_voice_number or ""})

    def action_ordomatics_voice_call_code(self):
        """The code read out in a call: some operators drop SMS from foreign senders."""
        self.ensure_one()
        return self._ordomatics_voice_post({"number": self.ordomatics_voice_number or "", "method": "call"})

    def action_ordomatics_voice_verify(self):
        self.ensure_one()
        return self._ordomatics_voice_post({"number": self.ordomatics_voice_number or "",
                                            "code": self.ordomatics_voice_code or ""})

    def action_ordomatics_voice_sync(self):
        self._ordomatics_voice_admin()
        if not self.env["ordomatics.voice"]._sync():
            raise UserError(_("The extensions could not be fetched from Ordomatics; try again later."))
        return {"type": "ir.actions.client", "tag": "reload"}
