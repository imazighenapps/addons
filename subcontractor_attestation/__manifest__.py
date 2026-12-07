# -*- coding: utf-8 -*-
{
    'name': 'Subcontractor Attestation Pro',
    'version': '19.0.1.0.0',
    'summary': 'Track subcontractor compliance documents (URSSAF vigilance, tax, decennial insurance) with expiry alerts and block progress billings when documents are missing or expired.',
    'description': '''Subcontractor Attestation Pro - Subcontractor compliance documents
======================================================================
Paying a subcontractor whose vigilance certificate, tax certificate or
decennial insurance has expired exposes your company to joint liability
and penalties. Subcontractor Attestation Pro maintains each
subcontractor's document register, alerts before expiry, and blocks
progress billings (situations de travaux) while required documents are
missing or expired.

* Subcontractor profiles with configurable required documents.
* Attestation register: URSSAF, tax, decennial, RC pro, qualifications.
* Validity and days-until-expiry computed automatically.
* Compliance status per subcontractor: compliant, expired, missing.
* Expiring-soon and expired filters for purchasing teams.
* Progress billings cannot be validated or invoiced with a
  non-compliant subcontractor (requires BTP Progress Billing Pro).
* Documents attached to each attestation. Multi-company.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 99.0,
    'currency': 'EUR',
    'depends': ['base', 'btp_situation_pro'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/subcontractor_attestation_views.xml',
        'data/cron.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}
