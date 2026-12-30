from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from ..tools.sms_api import SmsApiOrdomatics

REQUEST = "odoo.addons.sms_ordomatics.tools.sms_api.requests.request"


def _answer(status=200, body=None):
    response = MagicMock(ok=status < 400, status_code=status)
    response.json.return_value = body
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
    return response


@tagged("post_install", "-at_install")
class TestSmsRelay(TransactionCase):
    def setUp(self):
        super().setUp()
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("ordomatics.api_url", "https://platform.test/api/v1")
        params.set_param("sms_ordomatics.token", "ordo_ai_space")

    def test_odoo_sms_go_to_the_platform_once_it_is_set_up(self):
        self.assertIs(self.env.company._get_sms_api_class(), SmsApiOrdomatics)
        self.env["ir.config_parameter"].sudo().set_param("sms_ordomatics.token", False)
        self.assertIsNot(self.env.company._get_sms_api_class(), SmsApiOrdomatics)

    def test_an_sms_is_relayed_and_its_state_comes_back(self):
        partner = self.env["res.partner"].create({"name": "Awa", "phone": "+221 77 123 45 67"})
        sms = self.env["sms.sms"].create({"number": "+221771234567", "body": "Bonjour", "partner_id": partner.id})
        with patch(REQUEST, return_value=_answer(body=[{"uuid": sms.uuid, "state": "success", "credit": 1}])) as call:
            sms._send(unlink_sent=False)

        method, url = call.call_args.args
        self.assertEqual((method, url), ("POST", "https://platform.test/api/v1/sms/send"))
        self.assertEqual(call.call_args.kwargs["headers"]["Authorization"], "Bearer ordo_ai_space")
        self.assertEqual(call.call_args.kwargs["json"]["messages"][0]["numbers"][0]["uuid"], sms.uuid)
        self.assertEqual(sms.state, "pending")

    def test_odoos_own_send_goes_to_the_platform_not_iap(self):
        # What the SMS button runs: send() chooses the API itself, before _send().
        sms = self.env["sms.sms"].create({"number": "+221771234567", "body": "Bonjour"})
        with patch(REQUEST, return_value=_answer(body=[{"uuid": sms.uuid, "state": "success", "credit": 1}])) as call, \
                patch("odoo.addons.sms.tools.sms_api.SmsApi._send_sms_batch") as iap:
            sms.send(unlink_sent=False)
        iap.assert_not_called()
        self.assertEqual(call.call_args.args, ("POST", "https://platform.test/api/v1/sms/send"))
        self.assertEqual(sms.state, "pending")

    def test_without_the_platform_odoo_keeps_its_own_route(self):
        self.env["ir.config_parameter"].sudo().set_param("sms_ordomatics.token", False)
        sms = self.env["sms.sms"].create({"number": "+221771234567", "body": "Bonjour"})
        with patch(REQUEST) as call, patch("odoo.addons.sms.tools.sms_api.SmsApi._send_sms_batch",
                                           return_value=[{"uuid": sms.uuid, "state": "success"}]) as iap:
            sms.send(unlink_sent=False)
        call.assert_not_called()
        iap.assert_called_once()

    def test_a_refusal_shows_as_odoo_failure(self):
        sms = self.env["sms.sms"].create({"number": "+221771234567", "body": "Bonjour"})
        with patch(REQUEST, return_value=_answer(body=[{"uuid": sms.uuid, "state": "insufficient_credit"}])):
            sms._send(unlink_failed=False)
        self.assertEqual((sms.state, sms.failure_type), ("error", "sms_credit"))

    def test_an_unreachable_platform_is_a_server_error(self):
        sms = self.env["sms.sms"].create({"number": "+221771234567", "body": "Bonjour"})
        with patch(REQUEST, return_value=_answer(status=502)):
            sms._send(unlink_failed=False)
        self.assertEqual((sms.state, sms.failure_type), ("error", "sms_server"))

    def test_settings_show_the_sender_and_ask_for_another(self):
        status = {"request": {"name": "ACME", "state": "pending", "note": ""}, "approved": None}
        with patch(REQUEST, return_value=_answer(body=status)):
            opened = self.env["res.config.settings"].onchange({}, [], {"sms_ordomatics": {}})["value"]
            settings = self.env["res.config.settings"].create({})
        self.assertTrue(opened["sms_ordomatics"], "the page shows the sender name when it opens")
        self.assertEqual(settings.ordomatics_sms_sender, "ACME")
        self.assertIn("waiting for approval", settings.ordomatics_sms_status)

        settings.ordomatics_sms_sender = "Orange"
        with patch(REQUEST, return_value=_answer(400, {"detail": "Orange is reserved."})), \
                self.assertRaisesRegex(UserError, "reserved"):
            settings.action_ordomatics_sms_ask()
        settings.ordomatics_sms_sender = "ACME SHOP"
        with patch(REQUEST, return_value=_answer(body=status)) as call:
            settings.action_ordomatics_sms_ask()
        self.assertEqual((call.call_args.args[0], call.call_args.kwargs["json"]), ("POST", {"name": "ACME SHOP"}))
