# -*- coding: utf-8 -*-
{
    'name': 'FTTH Install Manager',
    'version': '19.0.1.0.0',
    'summary': 'Ordres d\'installation fibre FTTH : dossiers terrain '
               'complets et facturables à l\'acte, gates dures sur '
               'mesures, photos et signature, import CSV anti-doublon, '
               'reprises liées par imputabilité et brouillon de facture '
               'unique au donneur d\'ordre.',
    'description': """
FTTH Install Manager
====================

Les dossiers d'installation fibre sont rejetés par les donneurs
d'ordre quand une preuve manque : référence opérateur, ONT
sérialisé, fibres soudées, mesures de puissance et d'atténuation,
photos, signature du client relevée sur place. Le soir, le bureau
reconstitue ces dossiers sur Excel et le travail déjà exécuté
devient non facturable.

FTTH Install Manager met le dossier terrain au centre :

* Ordre de travail FTTH importé en masse par CSV (création
  atomique ligne par ligne, anti-doublon par référence donneur
  d'ordre), assigné manuellement par le bureau.
* Grille tarifaire par donneur d'ordre et type d'acte : prix
  d'acte, prix de reprise, pénalité d'échec informative et
  drapeaux d'exigence (mesures, photo, signature).
* Rapport d'installation 1–1 piloté par la grille : un dossier
  incomplet ne peut pas être complété ni validé. Aucun parseur
  OTDR, aucun mouvement de stock sur l'ONT (sérialisé en texte).
* Échec → reprise liée (tentative + 1) : prix de reprise selon
  l'imputabilité de l'échec parent (donneur d'ordre ou client :
  prix de reprise ; installateur : 0 €, aucun brouillon).
* Validation bureau : exactement une ligne facturable sur un
  brouillon ``out_invoice`` direct au donneur d'ordre, jamais
  posté automatiquement. Aucun ``sale.order``.
* Relance J+1 par activité sur les ordres planifiés hier non
  terminés, dashboard KPI du bureau (taux de réussite 1re visite,
  en attente de validation, dépassés, charge par technicien).

Dépendances fermées : base, mail, product, account, web.
""",
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': [
        'base',
        'mail',
        'product',
        'account',
        'web',
    ],
    # Ordre de chargement figé (spec §10) : sécurité (groupes,
    # droits, règles) puis séquence/cron, rapports AVANT les
    # actions/vues, actions AVANT les vues qui les référencent en
    # %(xmlid)d, dashboard AVANT les menus (xmlid nu).
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'report/ftth_installation_report.xml',
        'report/ftth_route_sheet_report.xml',
        'views/ftth_actions.xml',
        'views/ftth_views.xml',
        'views/ftth_dashboard_views.xml',
        'views/ftth_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ftth_install_manager/static/src/js/ftth_dashboard.js',
            'ftth_install_manager/static/src/components/ftth_dashboard.xml',
        ],
    },
    'demo': [
        'demo/demo.xml',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_work_orders.png',
        'static/description/screenshot_03_work_order.png',
        'static/description/screenshot_04_installation_report.png',
        'static/description/screenshot_05_route_sheet_pdf.png',
        'static/description/screenshot_06_connection_report_pdf.png',
        'static/description/screenshot_07_import_wizard.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
