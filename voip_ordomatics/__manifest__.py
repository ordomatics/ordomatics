{
    "name": "Ordomatics Voice",
    "version": "18.0.1.0.0",
    "category": "Technical",
    "summary": "Calls through the Ordomatics platform: each user's phone extension, and the number calls show",
    "author": "Ordomatics",
    "license": "LGPL-3",
    # The softphone is whichever one the database has: sip_voip, or Odoo's VoIP app.
    "depends": ["base_setup"],
    "external_dependencies": {"python": ["requests"]},
    "data": ["data/ir_cron.xml", "views/res_config_settings_views.xml"],
    "installable": True,
    "auto_install": False,
}
