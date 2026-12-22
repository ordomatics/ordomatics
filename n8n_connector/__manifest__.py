{
    "name": "n8n Connector",
    "version": "20.0.1.0.0",
    "category": "Technical",
    "summary": "Trigger n8n workflows from Odoo via webhooks",
    "license": "LGPL-3",
    "depends": ["base"],
    "data": [
        "views/n8n_webhook_views.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
    "auto_install": False,
}
