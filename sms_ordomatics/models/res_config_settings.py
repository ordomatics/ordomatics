import requests

from odoo import _, _lt, api, fields, models
from odoo.exceptions import UserError

from ..tools.sms_api import relay_call, relay_settings

STATES = {"pending": _lt("waiting for approval"), "approved": _lt("approved"), "refused": _lt("refused")}


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Loaded with the other settings: a compute is skipped when the page opens.
    sms_ordomatics = fields.Boolean(readonly=True)
    ordomatics_sms_sender = fields.Char(
        string="SMS sender name", help="What your SMS show as their sender: 1 to 11 letters, digits or spaces.")
    ordomatics_sms_status = fields.Char(string="Sender name status", readonly=True)

    @api.model
    def _ordomatics_sms_status(self):
        """Its sender as the platform sees it: the name to show and a line about it."""
        try:
            response = relay_call(self.env, "GET", "sender", timeout=5)
            response.raise_for_status()
            status = response.json()
        except (requests.RequestException, ValueError):
            return "", _("Ordomatics could not be reached; try again later.")
        asked, approved = status.get("request") or {}, status.get("approved")
        if not asked:
            return "", _("No sender name yet: choose one and ask for it.")
        line = _("%(name)s: %(state)s", name=asked["name"], state=str(STATES.get(asked["state"], asked["state"])))
        if asked.get("note"):
            line += " — %s" % asked["note"]
        if approved and approved != asked["name"]:
            line += _(" (your SMS go out as %s until then)", approved)
        return asked["name"], line

    @api.model
    def get_values(self):
        values = super().get_values()
        values["sms_ordomatics"] = bool(relay_settings(self.env))
        if values["sms_ordomatics"]:
            values["ordomatics_sms_sender"], values["ordomatics_sms_status"] = self._ordomatics_sms_status()
        return values

    def action_ordomatics_sms_ask(self):
        self.ensure_one()
        try:
            response = relay_call(self.env, "POST", "sender", {"name": self.ordomatics_sms_sender or ""}, timeout=10)
        except requests.RequestException:
            raise UserError(_("Ordomatics could not be reached; try again later."))
        if response.status_code == 400:
            raise UserError(response.json().get("detail") or _("This sender name was refused."))
        if not response.ok:
            raise UserError(_("Ordomatics answered %s; try again later.", response.status_code))
        return {"type": "ir.actions.client", "tag": "reload"}
