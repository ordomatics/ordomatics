from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["llm.provider"].search([("service", "=", "ordomatics")])._ordomatics_ensure_transcription_models()
