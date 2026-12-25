def migrate(cr, version):
    """The platform's address and token, kept under the module's new name."""
    for key in ("url", "token"):
        old, new = "ordomatics_mail_relay.%s" % key, "mail_ordomatics.%s" % key
        cr.execute("""
            UPDATE ir_config_parameter SET key = %s
             WHERE key = %s AND NOT EXISTS (SELECT 1 FROM ir_config_parameter WHERE key = %s)
        """, (new, old, new))
        cr.execute("DELETE FROM ir_config_parameter WHERE key = %s", (old,))
