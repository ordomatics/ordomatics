# sms_ordomatics

Odoo's SMS (`sms`: from chatter, marketing, reminders…) sent through the Ordomatics platform, under a
sender name of your company's.

* **Set up Ordomatics** writes `sms_ordomatics.url` and `sms_ordomatics.token`.
* In **Settings → SMS**, ask for a sender name (up to 11 letters and digits). Messages leave under it
  once the platform approves it; *Sender name status* shows where it stands.
* Each SMS is sent once even if Odoo retries; one the platform may have sent stays charged and is
  never sent twice.
* Senegal numbers (`+221…`) for now, up to 10 parts an SMS; paid from the project's SMS credits.

Not on Odoo? `POST /api/v1/sms/send` and `/api/v1/sms/sender` on
https://odoo.ordomatics.com/api/v1/docs.
