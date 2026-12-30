import base64
import logging

import requests

from odoo import api, models

_logger = logging.getLogger(__name__)

URL_PARAM = "ordomatics.api_url"     # the platform's /api/v1, shared by the *_ordomatics modules
TOKEN_PARAM = "mail_ordomatics.token"
# Written by Set up Ordomatics where the platform's services are not a choice: spaces and our own sites.
REQUIRED_PARAM = "ordomatics.relays_required"


class RelayError(Exception):
    pass


class RelaySession:
    """Stands where an SMTP connection would: Odoo prepares the message as for
    any server, and this hands it to the platform, which sends it from its own
    address with the writer as Reply-To. No mail credentials sit in this database."""

    # No __dict__: nothing that serialises the session (an RPC answer, a log) carries the token.
    __slots__ = ("url", "token")
    from_filter = False
    smtp_from = None
    mail_server_name = "Ordomatics"

    def __init__(self, url, token):
        self.url, self.token = url, token

    def send_message(self, message, smtp_from, smtp_to_list):
        try:
            response = requests.post(self.url + "/email/send", timeout=30, json={
                "message": base64.b64encode(message.as_bytes()).decode(),
                "to": list(smtp_to_list),
            }, headers={"Authorization": "Bearer %s" % self.token})
        except requests.RequestException as error:
            raise RelayError("The Ordomatics mail relay could not be reached: %s" % error) from error
        if not response.ok:
            try:
                reason = response.json().get("detail")
            except ValueError:
                reason = None
            raise RelayError(reason or "The Ordomatics mail relay answered %s." % response.status_code)
        return {}

    def quit(self):
        pass


class IrMailServer(models.Model):
    _inherit = "ir.mail_server"

    def _ordomatics_relay(self, own_server=False):
        """The relay, when the platform set one up: where it is required, whatever server the
        database has; elsewhere, only while the owner uses no server of their own."""
        params = self.env["ir.config_parameter"].sudo()
        url, token = params.get_param(URL_PARAM), params.get_param(TOKEN_PARAM)
        if not url or not token:
            return None
        if not params.get_param(REQUIRED_PARAM) and (own_server or self.sudo().search_count([])):
            return None
        return RelaySession(url.rstrip("/"), token)

    # It hands back a session holding the space's token: never over RPC.
    @api.private
    def connect(self, host=None, port=None, user=None, password=None, encryption=None,
                smtp_from=None, ssl_certificate=None, ssl_private_key=None, smtp_debug=False,
                mail_server_id=None, allow_archived=False):
        # A host given is a connection test of that server: left alone.
        if not host:
            relay = self._ordomatics_relay(own_server=bool(mail_server_id))
            if relay:
                return relay
        return super().connect(
            host=host, port=port, user=user, password=password, encryption=encryption,
            smtp_from=smtp_from, ssl_certificate=ssl_certificate, ssl_private_key=ssl_private_key,
            smtp_debug=smtp_debug, mail_server_id=mail_server_id, allow_archived=allow_archived)
