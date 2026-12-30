from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged

REQUEST = "odoo.addons.voip_ordomatics.models.voice.requests.request"


def _answer(status=200, body=None):
    response = MagicMock(ok=status < 400, status_code=status)
    response.json.return_value = body
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
    return response


@tagged("post_install", "-at_install")
class TestVoice(TransactionCase):
    def setUp(self):
        super().setUp()
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("ordomatics.api_url", "https://platform.test/api/v1")
        params.set_param("voip_ordomatics.token", "ordo_ai_space")
        self.users = self.env["res.users"].search([("share", "=", False)])

    def _platform(self):
        return {"ws_server": "wss://asterisk.ordomatics.com/ws", "sip_domain": "ordomatics.internal",
                "extensions": [{"ref": user.id, "number": 101 + i, "username": "sp9_%d" % (101 + i),
                                "secret": "s%d" % i} for i, user in enumerate(self.users)]}

    def test_every_internal_user_is_sent_with_the_space_token(self):
        with patch(REQUEST, return_value=_answer(body=self._platform())) as call:
            self.assertTrue(self.env["ordomatics.voice"]._sync())
        method, url = call.call_args.args
        self.assertEqual((method, url), ("POST", "https://platform.test/api/v1/telephony/extensions"))
        self.assertEqual(call.call_args.kwargs["headers"]["Authorization"], "Bearer ordo_ai_space")
        sent = {u["ref"] for u in call.call_args.kwargs["json"]["users"]}
        self.assertEqual(sent, {str(i) for i in self.users.ids})
        portal = self.env["res.users"].search([("share", "=", True)], limit=1)
        self.assertNotIn(portal.id, sent)

    def test_without_the_platform_nothing_happens(self):
        self.env["ir.config_parameter"].sudo().set_param("voip_ordomatics.token", False)
        with patch(REQUEST) as call:
            self.assertFalse(self.env["ordomatics.voice"]._sync())
        call.assert_not_called()

    def test_an_unreachable_platform_changes_nothing(self):
        with patch(REQUEST, return_value=_answer(502)):
            self.assertFalse(self.env["ordomatics.voice"]._sync())

    def test_sip_voip_gets_the_provider_and_each_users_account(self):
        if "sip.provider" not in self.env:
            self.skipTest("sip_voip is not installed")
        with patch(REQUEST, return_value=_answer(body=self._platform())):
            self.env["ordomatics.voice"]._sync()
        provider = self.env["sip.provider"].search([("name", "=", "Ordomatics")])
        self.assertEqual((provider.ws_server, provider.sip_domain, provider.mode),
                         ("wss://asterisk.ordomatics.com/ws", "ordomatics.internal", "prod"))
        account = self.env["sip.account"].search([("provider_id", "=", provider.id), ("user_id", "=", self.users[0].id)])
        self.assertEqual(account.extension, "sp9_101")

    def test_a_provider_of_its_own_first_is_left_alone_unless_ours_are_required(self):
        if "sip.provider" not in self.env:
            self.skipTest("sip_voip is not installed")
        Provider = self.env["sip.provider"].sudo()
        Provider.search([]).unlink()
        own = Provider.create({"name": "Own PBX", "ws_server": "wss://pbx.example/ws"})
        with patch(REQUEST, return_value=_answer(body=self._platform())):
            self.assertTrue(self.env["ordomatics.voice"]._sync())
        self.assertFalse(Provider.search([("name", "=", "Ordomatics")]))
        self.assertEqual(own.ws_server, "wss://pbx.example/ws")
        self.env["ir.config_parameter"].sudo().set_param("ordomatics.relays_required", True)
        with patch(REQUEST, return_value=_answer(body=self._platform())):
            self.env["ordomatics.voice"]._sync()
        ours = Provider.search([("name", "=", "Ordomatics")])
        self.assertTrue(self.env["sip.account"].search([("provider_id", "=", ours.id), ("user_id", "=", self.users[0].id)]))

    def test_a_space_registers_its_number_from_settings(self):
        with patch(REQUEST, return_value=_answer(body={"numbers": [{"number": "+221779998877", "state": "pending"}]})):
            opened = self.env["res.config.settings"].onchange({}, [], {
                "ordomatics_voice": {}, "ordomatics_voice_numbers": {}, "ordomatics_voice_number": {}})["value"]
            settings = self.env["res.config.settings"].create({})
        # What the page shows when it opens: the calls, and the number waiting for its code.
        self.assertTrue(opened["ordomatics_voice"])
        self.assertEqual(opened["ordomatics_voice_number"], "+221779998877")
        self.assertIn("+221779998877 (code sent)", settings.ordomatics_voice_numbers)
        settings.write({"ordomatics_voice_number": "+221779998877", "ordomatics_voice_code": "123456"})
        with patch(REQUEST, return_value=_answer(body={"numbers": []})) as call:
            settings.action_ordomatics_voice_verify()
        self.assertEqual(call.call_args.kwargs["json"], {"number": "+221779998877", "code": "123456"})
        with patch(REQUEST, return_value=_answer(body={"numbers": []})) as call:
            settings.action_ordomatics_voice_call_code()
        self.assertEqual(call.call_args.kwargs["json"], {"number": "+221779998877", "method": "call"})
        with patch(REQUEST, return_value=_answer(429, {"detail": "Too many codes today; try again tomorrow."})), \
                self.assertRaisesRegex(UserError, "Too many codes"):
            settings.action_ordomatics_voice_send_code()

    def test_only_an_administrator_manages_calls(self):
        clerk = self.env["res.users"].create({"name": "Clerk", "login": "clerk",
                                              "groups_id": [(6, 0, [self.env.ref("base.group_user").id])]})
        settings = self.env["res.config.settings"].create({})
        with patch(REQUEST) as call:
            values = self.env["res.config.settings"].with_user(clerk).get_values()
            with self.assertRaises(AccessError):
                settings.with_user(clerk).action_ordomatics_voice_sync()
            with self.assertRaises(AccessError):
                settings.with_user(clerk).action_ordomatics_voice_send_code()
        call.assert_not_called()
        self.assertFalse(values.get("ordomatics_voice_numbers"))

    def test_a_user_gone_loses_its_sip_voip_account(self):
        if "sip.provider" not in self.env:
            self.skipTest("sip_voip is not installed")
        with patch(REQUEST, return_value=_answer(body=self._platform())):
            self.env["ordomatics.voice"]._sync()
        answer = self._platform()
        answer["extensions"] = answer["extensions"][1:]
        with patch(REQUEST, return_value=_answer(body=answer)):
            self.env["ordomatics.voice"]._sync()
        account = self.env["sip.account"].with_context(active_test=False).search([("user_id", "=", self.users[0].id)])
        self.assertFalse(account.active)

    def _numbers(self):
        return {"numbers": [{"number": "+221779998877", "state": "verified", "default": False},
                            {"number": "+221779998878", "state": "verified", "default": True},
                            {"number": "+221779998879", "state": "pending", "default": False}]}

    def test_the_default_number_is_chosen_from_the_verified_ones(self):
        with patch(REQUEST, return_value=_answer(body=self._numbers())):
            values = self.env["res.config.settings"].get_values()
        Number = self.env["ordomatics.voice.number"]
        self.assertEqual(sorted(Number.search([]).mapped("number")),
                         ["+221779998877", "+221779998878", "+221779998879"])
        self.assertEqual(Number.browse(values["ordomatics_voice_default_id"]).number, "+221779998878")

        other = Number.search([("number", "=", "+221779998877")])
        settings = self.env["res.config.settings"].create({"ordomatics_voice_default_id": other.id})
        answer = self._numbers()
        answer["numbers"][0]["default"], answer["numbers"][1]["default"] = True, False
        with patch(REQUEST, return_value=_answer(body=answer)) as call:
            settings.execute()
        # Other modules' settings may ask the platform too: this is the one that matters.
        self.assertIn({"number": "+221779998877", "default": True}, [c.kwargs.get("json") for c in call.call_args_list])
        self.assertTrue(other.is_default)

        # A number Ordomatics no longer lists goes, and leaves the users who had it.
        self.users[0].ordomatics_caller_id = other
        with patch(REQUEST, return_value=_answer(body={"numbers": answer["numbers"][1:]})):
            self.env["res.config.settings"].get_values()
        self.assertFalse(self.users[0].ordomatics_caller_id)

    def test_a_users_own_number_goes_with_their_extension(self):
        with patch(REQUEST, return_value=_answer(body=self._numbers())):
            self.env["res.config.settings"].get_values()
        own = self.env["ordomatics.voice.number"].search([("number", "=", "+221779998877")])
        with patch.object(type(self.env["res.users"]), "_ordomatics_voice_resync") as resync:
            self.users[0].ordomatics_caller_id = own
        resync.assert_called_once()
        with patch(REQUEST, return_value=_answer(body=self._platform())) as call:
            self.env["ordomatics.voice"]._sync()
        sent = {u["ref"]: u["caller_id"] for u in call.call_args.kwargs["json"]["users"]}
        self.assertEqual(sent[str(self.users[0].id)], "+221779998877")
        self.assertIsNone(sent[str(self.users[1].id)] if len(self.users) > 1 else None)

    def test_calls_in_are_logged_once_missed_ones_included(self):
        if "sip.call" not in self.env:
            self.skipTest("sip_voip is not installed")
        awa = self.env["res.partner"].create({"name": "Awa", "mobile": "+221771234567"})
        user = self.users[0]
        calls = {"calls": [
            {"id": 7, "from": "+221771234567", "to": "+12185550100", "started": "2026-12-26T09:00:00.5Z",
             "seconds": 0, "answered_by": None, "charged": 0},
            {"id": 8, "from": None, "to": "+12185550100", "started": "2026-12-26T09:05:00Z",
             "seconds": 65, "answered_by": str(user.id), "charged": 30}]}
        with patch(REQUEST, side_effect=[_answer(body=calls), _answer(body={"calls": []})]) as call:
            self.assertTrue(self.env["ordomatics.voice"]._pull_calls())
        self.assertEqual(call.call_args_list[0].args, ("GET", "https://platform.test/api/v1/telephony/calls?after=0"))
        self.assertEqual(call.call_args_list[1].args, ("GET", "https://platform.test/api/v1/telephony/calls?after=8"))
        logged = self.env["sip.call"].search([("call_ref", "in", ["7", "8"])], order="call_ref")
        self.assertEqual([(c.state, c.partner_id, c.user_id, c.duration) for c in logged],
                         [("missed", awa, self.env.user, 0), ("ended", self.env["res.partner"], user, 65)])
        # Fetched again (the platform replays them): nothing new.
        with patch(REQUEST, return_value=_answer(body=calls)):
            self.env["ordomatics.voice"]._pull_calls(pages=1)
        self.assertEqual(self.env["sip.call"].search_count([("call_ref", "in", ["7", "8"])]), 2)

    def test_calls_in_wait_for_a_reachable_platform(self):
        if "sip.call" not in self.env:
            self.skipTest("sip_voip is not installed")
        with patch(REQUEST, return_value=_answer(502)):
            self.assertFalse(self.env["ordomatics.voice"]._pull_calls())
        self.assertFalse(self.env["ir.config_parameter"].sudo().get_param("voip_ordomatics.calls_after"))
