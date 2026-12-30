def migrate(cr, version):
    """The platform's /api/v1 address, from where this module reached the platform before:
    the *_ordomatics modules share it now. The old setting stays for images that still read it."""
    cr.execute("""
        INSERT INTO ir_config_parameter (key, value, create_uid, write_uid, create_date, write_date)
        SELECT 'ordomatics.api_url', left(rtrim(value, '/'), length(rtrim(value, '/')) - %(suffix)s) || '/api/v1',
               1, 1, now() at time zone 'UTC', now() at time zone 'UTC'
          FROM ir_config_parameter
         WHERE key = %(key)s AND rtrim(value, '/') LIKE '%%' || %(path)s
           AND NOT EXISTS (SELECT 1 FROM ir_config_parameter WHERE key = 'ordomatics.api_url')
    """, {"key": "mail_ordomatics.url", "path": '/mail/relay', "suffix": 11})
