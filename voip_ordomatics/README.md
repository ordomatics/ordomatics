# voip_ordomatics

Phone calls through the Ordomatics platform: an extension for each user, the number calls show, and
calls in logged in Odoo.

* **Set up Ordomatics** writes `voip_ordomatics.url` and `voip_ordomatics.token`.
* Every hour (and on demand: *Update the users' extensions* in Settings), each internal user gets an extension on the
  platform's SIP server. It is written where your softphone reads it: `sip_voip`'s `sip.provider` and
  `sip.account`, or Odoo Enterprise's `voip.provider`. No SIP password is typed by anyone.
* **The number calls show:** in Settings, enter a number you own, receive a code by SMS or call,
  enter it. Up to 5 numbers; one is the default, and each user may have their own
  (`res.users.ordomatics_caller_id`).
* Every minute, calls in that ended on the platform (answered or missed) are logged through
  `sip.call._record_ended`, when the softphone provides it.
* Calls are paid by the minute from the project's telephony credits.

Not on Odoo? `/api/v1/telephony/*` on https://odoo.ordomatics.com/api/v1/docs, with a SIP.js example.
