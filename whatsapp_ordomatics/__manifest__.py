{
    "name": "Ordomatics WhatsApp",
    "version": "18.0.1.1.0",
    "category": "Technical",
    "summary": "WhatsApp through the Ordomatics platform's gateway: no Meta key in the database",
    "description": """
The way a database's WhatsApp reaches the platform: the gateway's addresses, this
database's key, and the signature the platform puts on what it forwards (Meta's
webhooks, Flows screens). whatsapp_base depends on it; the other WhatsApp modules
go through whatsapp_base and never call this module themselves.

Set up Ordomatics writes its two settings, as for its siblings (mail, SMS, calls).
    """,
    "author": "Ordomatics",
    "license": "LGPL-3",
    "depends": ["ordomatics"],
    "external_dependencies": {"python": ["requests"]},
    "installable": True,
    "auto_install": False,
}
