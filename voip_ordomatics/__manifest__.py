{
    "name": "Ordomatics Voice",
    "version": "18.0.1.4.0",
    "category": "Technical",
    "summary": "Calls through the Ordomatics platform: each user's phone extension, the number calls show, calls in",
    "author": "Ordomatics",
    "license": "LGPL-3",
    # The softphone is whichever one the database has: sip_voip, or Odoo's VoIP app.
    "depends": ["ordomatics"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
    ],
    "installable": True,
    "auto_install": False,
}
