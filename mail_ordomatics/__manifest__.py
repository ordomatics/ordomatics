{
    "name": "Ordomatics Mail",
    "version": "18.0.1.1.0",
    # Was ordomatics_mail_relay in ordomatics/infra; the image setup renames it in place.
    "renamed_from": ["ordomatics_mail_relay"],
    "category": "Technical",
    "summary": "Sends mail through the Ordomatics platform when the database has no mail server of its own",
    "author": "Ordomatics",
    "license": "LGPL-3",
    "depends": ["base"],
    "external_dependencies": {"python": ["requests"]},
    "installable": True,
    "auto_install": False,
}
