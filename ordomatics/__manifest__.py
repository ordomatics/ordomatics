{
    "name": "Ordomatics",
    "version": "18.0.1.1.0",
    "category": "Technical",
    "summary": "Client-side access to the Ordomatics platform services",
    "description": """
Ordomatics
==========

What a space installs to reach the platform's services. Its Settings offer
**Set up Ordomatics**: the platform installs and connects what it offers the
space (AI, mail, SMS, calls), including what came after the space was set up.

Not to be confused with ``platform`` (ordomatics/odoo, addons/platform/
platform), the platform's own meta-module, once called ``ordomatics``.
    """,
    "author": "Ordomatics",
    "license": "LGPL-3",
    "depends": ["base_setup"],
    "data": ["views/res_config_settings_views.xml"],
    "installable": True,
    "auto_install": False,
}
