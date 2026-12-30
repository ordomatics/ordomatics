import base64
import email
from email.message import EmailMessage
from unittest.mock import MagicMock, patch

from odoo.exceptions import AccessError
from odoo.service.model import get_public_method
from odoo.tests.common import TransactionCase, tagged

from ..models.ir_mail_server import RelayError, RelaySession

POST = "odoo.addons.mail_ordomatics.models.ir_mail_server.requests.post"


@tagged("post_install", "-at_install")
class TestRelay(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env["ir.mail_server"].search([]).unlink()
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("ordomatics.api_url", "https://platform.test/api/v1")
        params.set_param("mail_ordomatics.token", "ordo_ai_space")

    def _message(self):
        message = EmailMessage()
        message["From"] = "admin@acme.sn"
        message["To"] = "client@example.com"
        message["Subject"] = "Invitation"
        message.set_content("Bonjour")
        return message

    def test_without_a_server_of_its_own_mail_goes_to_the_relay(self):
        session = self.env["ir.mail_server"].connect()
        self.assertIsInstance(session, RelaySession)

        with patch(POST, return_value=MagicMock(ok=True)) as post:
            session.send_message(self._message(), "admin@acme.sn", ["client@example.com", "bcc@example.com"])

        kwargs = post.call_args.kwargs
        self.assertEqual(post.call_args.args[0], "https://platform.test/api/v1/email/send")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer ordo_ai_space")
        self.assertEqual(kwargs["json"]["to"], ["client@example.com", "bcc@example.com"])
        sent = email.message_from_bytes(base64.b64decode(kwargs["json"]["message"]))
        self.assertEqual(sent["Subject"], "Invitation")

    def test_a_server_of_its_own_wins(self):
        self.env["ir.mail_server"].create({"name": "Own", "smtp_host": "smtp.acme.sn"})
        self.assertIsNone(self.env["ir.mail_server"]._ordomatics_relay())

    def test_where_the_relay_is_required_it_wins_over_any_server(self):
        own = self.env["ir.mail_server"].create({"name": "Resend", "smtp_host": "smtp.resend.com"})
        self.env["ir.config_parameter"].sudo().set_param("ordomatics.relays_required", "True")
        servers = self.env["ir.mail_server"]
        self.assertIsInstance(servers.connect(), RelaySession)
        self.assertIsInstance(servers.connect(mail_server_id=own.id), RelaySession)

    def test_a_server_chosen_for_a_mail_is_used_where_the_relay_is_not_required(self):
        self.assertIsNone(self.env["ir.mail_server"]._ordomatics_relay(own_server=True))

    def test_without_the_platform_setup_nothing_changes(self):
        self.env["ir.config_parameter"].sudo().set_param("mail_ordomatics.token", False)
        self.assertIsNone(self.env["ir.mail_server"]._ordomatics_relay())

    def test_a_refusal_fails_the_mail_with_the_platform_reason(self):
        refused = MagicMock(ok=False, status_code=402)
        refused.json.return_value = {"detail": "This space has no email credits left"}
        session = self.env["ir.mail_server"]._ordomatics_relay()
        with patch(POST, return_value=refused), self.assertRaisesRegex(RelayError, "no email credits"):
            session.send_message(self._message(), "admin@acme.sn", ["client@example.com"])

    def test_its_session_and_token_never_leave_over_rpc(self):
        with self.assertRaises(AccessError):
            get_public_method(self.env["ir.mail_server"], "connect")
        self.assertFalse(hasattr(self.env["ir.mail_server"]._ordomatics_relay(), "__dict__"))
