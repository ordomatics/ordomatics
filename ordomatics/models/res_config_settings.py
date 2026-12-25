import requests

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError

URL_PARAM, TOKEN_PARAM = "ordomatics.url", "ordomatics.token"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Loaded with the other settings: a compute is skipped when the page opens.
    ordomatics_connected = fields.Boolean(readonly=True)

    def _ordomatics_settings(self):
        params = self.env["ir.config_parameter"].sudo()
        url, token = params.get_param(URL_PARAM), params.get_param(TOKEN_PARAM)
        return (url.rstrip("/"), token) if url and token else None

    def get_values(self):
        return dict(super().get_values(), ordomatics_connected=bool(self._ordomatics_settings()))

    def action_ordomatics_setup(self):
        """The platform sets the space up again: the services added since come with it."""
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only an administrator sets up Ordomatics."))
        connection = self._ordomatics_settings()
        if not connection:
            raise UserError(_("This space is not connected to Ordomatics yet; contact us."))
        url, token = connection
        try:
            response = requests.post(url + "/saas/setup", json={}, timeout=15,
                                     headers={"Authorization": "Bearer %s" % token})
        except requests.RequestException as error:
            raise UserError(_("Ordomatics could not be reached; try again later.")) from error
        if not response.ok:
            try:
                reason = response.json().get("error")
            except ValueError:
                reason = None
            raise UserError(reason or _("Ordomatics answered %s; try again later.", response.status_code))
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "type": "success", "sticky": False,
            "message": _("Ordomatics is setting up your space: it takes a few minutes."),
        }}
