# -*- coding: utf-8 -*-
{
    'name': 'Holiday Lighting Manager',
    'version': '19.0.1.0.0',
    'summary': "Contrats de saison, cartons du client, plans d'installation par propriété, "
               "visites de pose/dépannage/démontage et jalons de facturation pour les "
               "entreprises d'installation de décorations lumineuses.",
    'description': """Holiday Lighting Manager — Décorations lumineuses saisonnières
======================================================================
Pour chaque propriété sous contrat de saison, le module sait quels cartons
du client existent, où ils sont rangés et quand ils sont entrés/sortis,
quel plan d'installation par zone s'applique et s'il a été validé par le
client, quelles visites (pose, dépannage, démontage) restent à faire avant
les dates promises, et ce qui a été facturé en acompte et en solde.

* Propriétés avec zones, accès et photos de référence.
* Plan d'installation par propriété, validé par le client, réutilisable
  chaque saison.
* Cartons du client suivis par mouvements datés (entrée en stockage /
  sortie vers le site), contenu structuré par zone et couleur.
* Visites de pose, dépannage et démontage avec équipe, checklist cochable,
  photos avant/après et signature client saisie.
* Confirmation du contrat : génération des visites de saison et des deux
  brouillons de jalons (acompte à la confirmation, solde à la pose).
* Gate « stockage complet » : un écart de carton exige un motif saisi.
* Dashboard de supervision, alertes quotidiennes par activités et deux
  documents PDF (contrat avec inventaire des biens client, fiche
  d'installation).

Multi-société. Aucune dépendance aux modules de stock fournisseur : les
biens suivis sont ceux du client. Aucune règle fiscale ou de saisonnalité
locale : les dates de saison sont libres.
""",
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 139.0,
    'currency': 'EUR',
    'depends': ['base', 'mail', 'product', 'account', 'web'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/hl_data.xml',
        'report/hl_report.xml',
        'views/hl_views.xml',
        'views/hl_dashboard_views.xml',
        'views/hl_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'holiday_lighting_manager/static/src/js/hl_dashboard.js',
            'holiday_lighting_manager/static/src/components/hl_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_properties.png',
        'static/description/screenshot_03_property.png',
        'static/description/screenshot_04_contract.png',
        'static/description/screenshot_05_visit.png',
        'static/description/screenshot_06_contract_pdf.png',
        'static/description/screenshot_07_installation_sheet_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
