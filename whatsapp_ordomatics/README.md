# whatsapp_ordomatics

How a database's WhatsApp reaches the Ordomatics platform: no Meta app, token or secret in the
database. It holds no UI; WhatsApp modules (e.g. `whatsapp_base`) build on it.

* **Set up Ordomatics** writes `whatsapp_ordomatics.url` and `whatsapp_ordomatics.token`.
* Sending: `Gateway.from_env(env)` (None until set up) is Meta's Graph API through the platform,
  which adds Meta's token and checks every id is your project's own.

```python
from odoo.addons.whatsapp_ordomatics.tools.gateway import Gateway, signed_by_platform

gateway = Gateway.from_env(self.env)
numbers = gateway.numbers().json()["data"]            # the numbers the platform gave this project
gateway.request("POST", "%s/messages" % numbers[0]["phone_number_id"], json={
    "messaging_product": "whatsapp", "to": "221771234567", "type": "text", "text": {"body": "Hello"}})
photo = gateway.media(media_id).content                # a media a contact sent
```

* Receiving: the platform forwards Meta's webhooks (and Flows requests) to your database's
  `/whatsapp/api/webhook` (and `/whatsapp/flows/endpoint`), signed in `X-Ordomatics-Signature`.
  Check it before trusting a body:

```python
if not signed_by_platform(request.env, request.httprequest.get_data(), request.httprequest.headers.get("X-Ordomatics-Signature")):
    return request.make_response("", status=403)
```

* Messages and calls are paid from the project's WhatsApp credits.

Not on Odoo? `/api/v1/whatsapp/*` on https://odoo.ordomatics.com/api/v1/docs: the same Graph routes,
and receiving at an address of your own (signed with your own secret) or by pulling the events.
