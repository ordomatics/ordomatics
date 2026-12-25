from unittest.mock import MagicMock, patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

POST = "odoo.addons.ordomatics.models.res_config_settings.requests.post"


@tagged("post_install", "-at_install")
class TestSetup(TransactionCase):
    def setUp(self):
        super().setUp()
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("ordomatics.url", "https://odoo.ordomatics.com/")
        params.set_param("ordomatics.token", "ordo_ai_x")
        self.settings = self.env["res.config.settings"].create({})

    def _answer(self, status, body):
        return MagicMock(ok=status < 400, status_code=status, json=MagicMock(return_value=body))

    def test_the_platform_is_asked_with_the_space_token(self):
        with patch(POST, return_value=self._answer(200, {"state": "busy"})) as post:
            action = self.settings.action_ordomatics_setup()
        self.assertEqual(post.call_args.args[0], "https://odoo.ordomatics.com/saas/setup")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer ordo_ai_x")
        self.assertEqual(action["tag"], "display_notification")

    def test_the_platform_refusal_is_shown_as_it_says(self):
        with patch(POST, return_value=self._answer(429, {"error": "Set up less than 10 minutes ago; try again later."})):
            with self.assertRaisesRegex(UserError, "10 minutes"):
                self.settings.action_ordomatics_setup()

    def test_only_an_administrator_asks(self):
        user = self.env["res.users"].create({"name": "Awa", "login": "awa", "groups_id": [(6, 0, [self.env.ref("base.group_user").id])]})
        with patch(POST) as post, self.assertRaises(AccessError):
            self.settings.with_user(user).action_ordomatics_setup()
        post.assert_not_called()

    def test_a_space_not_connected_is_told_so(self):
        self.env["ir.config_parameter"].sudo().set_param("ordomatics.token", False)
        self.assertFalse(self._opened())
        with self.assertRaisesRegex(UserError, "not connected"):
            self.settings.action_ordomatics_setup()

    def _opened(self):
        """What the Settings page shows when it opens."""
        return self.env["res.config.settings"].onchange({}, [], {"ordomatics_connected": {}})["value"].get("ordomatics_connected")

    def test_a_connected_space_is_offered_the_button(self):
        self.assertTrue(self._opened())
