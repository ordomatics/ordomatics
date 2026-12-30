import logging
from datetime import datetime

import requests

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

URL_PARAM = "ordomatics.api_url"     # the platform's /api/v1, shared by the *_ordomatics modules
TOKEN_PARAM = "voip_ordomatics.token"
CALLS_PARAM = "voip_ordomatics.calls_after"     # the last call in the platform reported
REQUIRED_PARAM = "ordomatics.relays_required"   # set by Set up Ordomatics where our services are required
PROVIDER = "Ordomatics"


def settings(env):
    """The platform's address and this database's token, when the platform set them up."""
    params = env["ir.config_parameter"].sudo()
    url, token = params.get_param(URL_PARAM), params.get_param(TOKEN_PARAM)
    return (url.rstrip("/"), token) if url and token else None


def platform(env, method, path, payload=None, timeout=15):
    url, token = settings(env)
    return requests.request(method, "%s/telephony%s" % (url, path), json=payload, timeout=timeout,
                            headers={"Authorization": "Bearer %s" % token})


class OrdomaticsVoice(models.AbstractModel):
    """Keeps every user's phone extension on the platform, and writes it where this
    database's softphone reads it. No telephony credentials sit here but the users' own."""

    _name = "ordomatics.voice"
    _description = "Calls through Ordomatics"

    @api.model
    def _sync(self):
        if not settings(self.env):
            return False
        users = self.env["res.users"].sudo().search([("share", "=", False)])
        try:
            response = platform(self.env, "POST", "/extensions", {"users": [
                {"ref": str(user.id), "name": user.name, "caller_id": user.ordomatics_caller_id.number or None}
                for user in users]})
            response.raise_for_status()
            answer = response.json()
        except (requests.RequestException, ValueError) as error:
            _logger.warning("ordomatics voice: extensions not synced: %s", error)
            return False
        by_user = {int(e["ref"]): e for e in answer.get("extensions", []) if str(e.get("ref", "")).isdigit()}
        if "sip.provider" in self.env:
            self._write_sip_voip(answer, by_user)
        if "voip.provider" in self.env:
            self._write_odoo_voip(answer, by_user)
        return True

    @api.model
    def _pull_calls(self, pages=5):
        """Calls in that ended on the platform, logged by the softphone module: missed ones too,
        and those no tab was open for."""
        Call = self.env["sip.call"] if "sip.call" in self.env else None
        if Call is None or not hasattr(Call, "_record_ended") or not settings(self.env):
            return False
        params = self.env["ir.config_parameter"].sudo()
        Users = self.env["res.users"].sudo()
        for _page in range(pages):
            after = int(params.get_param(CALLS_PARAM, "0") or 0)
            try:
                response = platform(self.env, "GET", "/calls?after=%d" % after)
                response.raise_for_status()
                calls = [c for c in response.json()["calls"] if int(c["id"]) > after]
            except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                _logger.warning("ordomatics voice: calls in not fetched: %s", error)
                return False
            if not calls:
                return True
            entries = []
            for call in calls:
                ref = str(call.get("answered_by") or "")
                entries.append({
                    "ref": call["id"], "number": call.get("from"), "seconds": int(call.get("seconds") or 0),
                    "started": datetime.fromisoformat(call["started"].replace("Z", "")).replace(tzinfo=None),
                    "user": Users.browse(int(ref)).exists() if ref.isdigit() else None,
                })
            Call.sudo()._record_ended(entries)
            params.set_param(CALLS_PARAM, str(max(int(c["id"]) for c in calls)))
        return True

    def _required(self):
        return bool(self.env["ir.config_parameter"].sudo().get_param(REQUIRED_PARAM))

    @api.model
    def _write_sip_voip(self, answer, by_user):
        Provider = self.env["sip.provider"].sudo()
        # Its softphone uses the company's first provider: one of its own there is the owner's choice.
        default = Provider._get_default_provider()
        if default and default.name != PROVIDER and not self._required():
            _logger.info("ordomatics voice: %s is this company's provider; ours left as it is", default.name)
            return
        provider = Provider.search([("name", "=", PROVIDER), ("company_id", "=", self.env.company.id)], limit=1) \
            or Provider.create({"name": PROVIDER, "company_id": self.env.company.id, "ws_server": answer["ws_server"]})
        provider.write({"ws_server": answer["ws_server"], "sip_domain": answer["sip_domain"], "mode": "prod"})
        Account = self.env["sip.account"].sudo().with_context(active_test=False)
        accounts = Account.search([("provider_id", "=", provider.id)])
        for user_id, extension in by_user.items():
            values = {"extension": extension["username"], "secret": extension["secret"], "active": True}
            account = accounts.filtered(lambda a: a.user_id.id == user_id)[:1]
            if account:
                account.write(values)
            else:
                accounts |= Account.create(dict(values, user_id=user_id, provider_id=provider.id))
        accounts.filtered(lambda a: a.user_id.id not in by_user).write({"active": False})

    @api.model
    def _write_odoo_voip(self, answer, by_user):
        Provider = self.env["voip.provider"].sudo()
        provider = Provider.search([("name", "=", PROVIDER)], limit=1) or Provider.create({"name": PROVIDER})
        provider.write({"ws_server": answer["ws_server"], "pbx_ip": answer["sip_domain"], "mode": "prod"})
        Settings = self.env["res.users.settings"].sudo()
        required = self._required()
        for user in self.env["res.users"].sudo().browse(list(by_user)):
            extension = by_user[user.id]
            settings = Settings._find_or_create_for_user(user)
            # A user on another provider chose it, unless ours are required here.
            if settings.voip_provider_id and settings.voip_provider_id != provider and not required:
                continue
            settings.write({
                "voip_provider_id": provider.id, "voip_username": extension["username"],
                "voip_secret": extension["secret"]})
        # A user gone from the list loses the login, as sip_voip's accounts are archived.
        Settings.search([("voip_provider_id", "=", provider.id), ("user_id", "not in", list(by_user))]).write(
            {"voip_provider_id": False, "voip_username": False, "voip_secret": False})


class OrdomaticsVoiceNumber(models.Model):
    """The numbers this space registered, as Ordomatics lists them: what the default and each
    user's own number are chosen from. Ordomatics checks the choice again."""

    _name = "ordomatics.voice.number"
    _description = "Number calls can show"
    _rec_name = "number"
    _order = "number"

    number = fields.Char(required=True, readonly=True)
    state = fields.Selection([("pending", "Code sent"), ("verified", "Verified")], readonly=True)
    is_default = fields.Boolean(string="Default", readonly=True)

    _sql_constraints = [("number_unique", "UNIQUE(number)", "This number is already listed.")]

    @api.model
    def _mirror(self, numbers):
        """Matches Ordomatics' list ([{number, state, default}]); writes only what changed."""
        mine = {n.number: n for n in self.sudo().search([])}
        for item in numbers:
            values = {"state": item.get("state"), "is_default": bool(item.get("default"))}
            number = mine.pop(item["number"], None)
            if not number:
                self.sudo().create(dict(values, number=item["number"]))
            elif (number.state, number.is_default) != (values["state"], values["is_default"]):
                number.write(values)
        if mine:
            self.sudo().browse([n.id for n in mine.values()]).unlink()


class ResUsers(models.Model):
    _inherit = "res.users"

    ordomatics_caller_id = fields.Many2one(
        "ordomatics.voice.number", string="Calls show", ondelete="set null",
        domain=[("state", "=", "verified")], groups="base.group_system",
        help="One of the space's verified numbers, for this user's calls; empty: the space's default number.")

    def _ordomatics_voice_resync(self):
        if settings(self.env):
            self.env.ref("voip_ordomatics.ir_cron_voice_sync")._trigger()

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users._ordomatics_voice_resync()
        return users

    def write(self, vals):
        result = super().write(vals)
        if {"active", "name", "share", "group_ids", "groups_id", "ordomatics_caller_id"} & set(vals):
            self._ordomatics_voice_resync()
        return result
