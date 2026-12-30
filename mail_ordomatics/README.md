# mail_ordomatics

Odoo's outgoing email, sent through the Ordomatics platform: no mail server to run or configure.

* **Set up Ordomatics** (Settings, the `ordomatics` module) writes `mail_ordomatics.url` and
  `mail_ordomatics.token`; nothing else to set.
* Mail goes through the platform while the database has no outgoing mail server of its own. Add one
  and Odoo uses it instead, unless the project requires the platform (`ordomatics.relays_required`).
* It goes out from the platform's address, signed (SPF, DKIM), named `<sender> (<project> via
  Ordomatics)`, with your sender as `Reply-To`.
* Paid from the project's email credits; 300 emails a day and 50 recipients an email by default.

Not on Odoo? The same service is `POST /api/v1/email/send` on https://odoo.ordomatics.com/api/v1/docs.
