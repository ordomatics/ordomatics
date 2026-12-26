from collections import defaultdict

from odoo import models

from ..tools.sms_api import SmsApiOrdomatics


class SmsSms(models.Model):
    _inherit = "sms.sms"

    def _split_by_api(self):
        # Odoo's send() picks the API here, not from the company: IAP unless overridden.
        by_company = defaultdict(lambda: self.browse())
        for sms in self:
            by_company[sms._get_sms_company()] += sms
        others = self.browse()
        for company, company_sms in by_company.items():
            if company._get_sms_api_class() is SmsApiOrdomatics:
                yield SmsApiOrdomatics(self.env), company_sms
            else:
                others |= company_sms
        if others:
            yield from super(SmsSms, others)._split_by_api()
