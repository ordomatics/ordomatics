{
    "name": "Ordomatics SMS",
    "version": "18.0.1.2.1",
    # Was ordomatics_sms_relay in ordomatics/infra; the image setup renames it in place.
    "renamed_from": ["ordomatics_sms_relay"],
    "category": "Technical",
    "summary": "Sends Odoo's SMS through the Ordomatics platform, under the sender name the company registered",
    "author": "Ordomatics",
    "license": "LGPL-3",
    "depends": ["sms", "ordomatics"],
    "external_dependencies": {"python": ["requests"]},
    "data": ["views/res_config_settings_views.xml"],
    "installable": True,
    "auto_install": False,
}
