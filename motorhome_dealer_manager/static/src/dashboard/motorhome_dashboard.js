/** @odoo-module **/
import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// Libellés des états d'ordre (§9.1) et des zones atelier (§5.6),
// préparés en JS pour un template sans logique.
const ORDER_STATES = [
    ["draft", _t("Brouillon")],
    ["quote_accepted", _t("Devis accepté")],
    ["in_workshop", _t("En atelier")],
    ["checklist", _t("Checklist zones")],
    ["done", _t("Terminé")],
    ["invoiced", _t("Facturé (brouillon créé)")],
    ["cancelled", _t("Annulé")],
];

const ZONE_TYPES = [
    ["engine", _t("Moteur")],
    ["habitation", _t("Cellule")],
    ["accessories", _t("Accessoires")],
];

function fmtCount(value) {
    return String(Math.round(Number(value) || 0));
}

function fmtAmount(value) {
    return Number(value || 0).toLocaleString("fr-FR", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });
}

export class MotorhomeDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            loading: true,
            errorMessage: "",
            data: false,
            labels: {
                title: _t("Tableau de bord Motorhome"),
                generatedFor: _t("Données du"),
                refresh: _t("Actualiser"),
                loading: _t("Chargement du tableau de bord…"),
                loadError: _t("Impossible de charger le tableau de bord. Vérifiez vos droits d'accès puis réessayez."),
                unitsDue: _t("Échéances dues"),
                unitsDueSoon: _t("dans le délai de campagne"),
                unitsOverdue: _t("Révisions en retard"),
                unitsOverdueSub: _t("échéance moteur ou cellule dépassée"),
                unitsTotal: _t("Unités suivies"),
                unitsTotalSub: _t("camping-cars et caravanes au registre"),
                warrantyOpen: _t("Garanties ouvertes"),
                warrantyOpenSub: _t("réclamations en cours ou soumises"),
                campaignLead: _t("délai de campagne (jours)"),
                byState: _t("Atelier par état"),
                byZone: _t("Zones ouvertes en atelier"),
                park: _t("Parc de gardiennage"),
                parkOccupied: _t("Emplacements occupés"),
                parkFree: _t("Emplacements libres"),
                parkOf: _t("sur"),
                parkOccupancy: _t("Taux d'occupation"),
                storage: _t("Gardiennage du mois"),
                storageDrafts: _t("Factures brouillons du mois"),
                storageAmount: _t("Montant HT des brouillons"),
                storageActive: _t("Contrats actifs"),
            },
        });
        onWillStart(() => this.load());
    }

    async load() {
        try {
            // Appel RPC figé §10.1 : get_dashboard_data() SANS argument.
            // Enveloppe ORM Odoo 18 : orm.call(model, method, args) avec args = [].
            const raw = await this.orm.call(
                "motorhome.dashboard", "get_dashboard_data", []);
            this.state.data = this.formatData(raw || {});
            this.state.errorMessage = "";
        } catch (e) {
            // État d'erreur explicite ; les données déjà affichées sont conservées.
            this.state.errorMessage = this.state.labels.loadError;
        }
        this.state.loading = false;
    }

    async refresh() {
        this.state.loading = true;
        await this.load();
    }

    formatData(raw) {
        // Les 14 clés §10.2 sont toujours présentes côté backend ;
        // les lectures restent défensives (valeurs par défaut à 0 / "").
        const byState = raw.repair_orders_by_state || {};
        const byZone = raw.repair_orders_by_zone || {};
        const parkTotal = Number(raw.yard_locations_total) || 0;
        const parkOccupied = Number(raw.yard_locations_occupied) || 0;
        const parkFree = Number(raw.yard_locations_free) || 0;
        const occupancy = parkTotal > 0
            ? Math.round((parkOccupied / parkTotal) * 100) + " %"
            : "0 %";
        return {
            generatedForDate: raw.generated_for_date || "",
            campaignLeadDays: fmtCount(raw.campaign_lead_days),
            unitsDueSoon: fmtCount(raw.units_due_soon),
            unitsOverdue: fmtCount(raw.units_overdue),
            unitsTotal: fmtCount(raw.units_total),
            warrantyOpen: fmtCount(raw.warranty_open),
            stateRows: ORDER_STATES.map(([key, label]) => ({
                key: key,
                label: label,
                count: fmtCount(byState[key]),
            })),
            zoneRows: ZONE_TYPES.map(([key, label]) => ({
                key: key,
                label: label,
                count: fmtCount(byZone[key]),
            })),
            parkTotal: fmtCount(parkTotal),
            parkOccupied: fmtCount(parkOccupied),
            parkFree: fmtCount(parkFree),
            parkOccupancy: occupancy,
            storageContractsActive: fmtCount(raw.storage_contracts_active),
            storageInvoicesDraftMonth: fmtCount(raw.storage_invoices_draft_month),
            storageDraftMonthAmount: fmtAmount(raw.storage_draft_month_amount),
        };
    }
}
MotorhomeDashboard.template = "motorhome_dealer_manager.Dashboard";

registry.category("actions").add("motorhome_dealer_manager.dashboard", MotorhomeDashboard);
