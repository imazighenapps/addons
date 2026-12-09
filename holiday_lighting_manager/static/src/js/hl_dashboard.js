/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// Holiday Lighting dashboard (specification section 18).
// ONE rpc call: hl.contract.get_dashboard_data() @api.model.
// All formatting (counts, amount, dates, team names, state strip,
// list lines) is precomputed HERE; the XML template only shows.
export class HolidayLightingDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            error: false,
            data: false,
            labels: {
                title: _t("Tableau de bord — Décorations lumineuses"),
                refresh: _t("Actualiser"),
                loading: _t("Chargement du tableau de bord..."),
                error: _t("Les données du tableau de bord ont échoué à se charger. Utilisez Actualiser pour réessayer."),
                generatedAt: _t("Généré le"),
                installations7: _t("Installations à 7 jours"),
                correctiveOpen: _t("Dépannages ouverts"),
                boxesStorage: _t("Cartons en stock"),
                boxesCustomer: _t("Cartons chez le client"),
                renewals60: _t("Contrats à renouveler (J-60)"),
                draftInvoices: _t("Brouillons jalons de saison"),
                visitsWord: _t("visite(s)"),
                boxesWord: _t("carton(s)"),
                contractsWord: _t("contrat(s)"),
                draftAmount: _t("Montant des brouillons"),
                upcomingInstallations: _t("Prochaines installations"),
                openCorrectives: _t("Dépannages ouverts"),
                renewalsTitle: _t("Renouvellements à venir (J-60)"),
                boxesByPartner: _t("Cartons par client"),
                noneInstallations: _t("Aucune installation planifiée dans les 7 prochains jours."),
                noneCorrectives: _t("Aucun dépannage ouvert."),
                noneRenewals: _t("Aucun contrat à renouveler dans les 60 prochains jours."),
                noneBoxes: _t("Aucun carton de client enregistré."),
                teamWord: _t("Équipe"),
                partnerWord: _t("Client"),
                seasonEndWord: _t("Fin de saison"),
                autoRenewYes: _t("Renouvellement auto : Oui"),
                autoRenewNo: _t("Renouvellement auto : Non"),
                inStorageWord: _t("en stock"),
                atCustomerWord: _t("chez le client"),
                contractsByState: _t("Contrats par état"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const raw = await this.orm.call(
                "hl.contract", "get_dashboard_data", []);
            this.state.data = this._prepare(raw || {});
            this.state.error = false;
        } catch (e) {
            this.state.data = false;
            this.state.error = true;
        }
        this.state.loading = false;
    }

    _countLabel(value) {
        return new Intl.NumberFormat(undefined).format(Number(value) || 0);
    }

    _amountLabel(value) {
        return new Intl.NumberFormat(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        }).format(Number(value) || 0);
    }

    _shortDateTime(value) {
        // "YYYY-MM-DD HH:MM:SS" -> "YYYY-MM-DD HH:MM"
        const text = String(value || "");
        return text.length >= 16 ? text.slice(0, 16) : text;
    }

    _addDays(dateTime, days) {
        const text = String(dateTime || "");
        const datePart = text.slice(0, 10).split("-");
        const timePart = text.slice(11, 19).split(":");
        const year = Number(datePart[0]) || 0;
        const month = (Number(datePart[1]) || 1) - 1;
        const day = Number(datePart[2]) || 1;
        const hour = Number(timePart[0]) || 0;
        const minute = Number(timePart[1]) || 0;
        const second = Number(timePart[2]) || 0;
        const date = new Date(Date.UTC(year, month, day, hour, minute, second));
        date.setUTCDate(date.getUTCDate() + days);
        const y = date.getUTCFullYear();
        const m = String(date.getUTCMonth() + 1).padStart(2, "0");
        const d = String(date.getUTCDate()).padStart(2, "0");
        const hh = String(date.getUTCHours()).padStart(2, "0");
        const mm = String(date.getUTCMinutes()).padStart(2, "0");
        const ss = String(date.getUTCSeconds()).padStart(2, "0");
        return y + "-" + m + "-" + d + " " + hh + ":" + mm + ":" + ss;
    }

    _visitLines(visits) {
        const labels = this.state.labels;
        return (visits || []).map((v) => {
            const teams = (v.team_names || []).filter(Boolean).join(", ");
            return {
                key: "visit-" + v.visit_id,
                visit_id: v.visit_id,
                title: v.property_name || v.name || "",
                subtitle: v.partner_name || "",
                meta: [
                    this._shortDateTime(v.date_planned),
                    teams ? labels.teamWord + " : " + teams : "",
                ].filter(Boolean).join(" - "),
            };
        });
    }

    _renewalLines(contracts) {
        const labels = this.state.labels;
        return (contracts || []).map((c) => ({
            key: "contract-" + c.contract_id,
            contract_id: c.contract_id,
            title: c.property_name || c.name || "",
            subtitle: [c.name, c.partner_name].filter(Boolean).join(" - "),
            meta: [
                labels.seasonEndWord + " : " + String(c.effective_season_end || "").slice(0, 10),
                c.auto_renew ? labels.autoRenewYes : labels.autoRenewNo,
            ].filter(Boolean).join(" - "),
        }));
    }

    _partnerBoxLines(rows) {
        const labels = this.state.labels;
        return (rows || []).map((r) => {
            const inStock = Number(r.boxes_in_storage) || 0;
            const atCustomer = Number(r.boxes_at_customer) || 0;
            return {
                key: "partner-" + r.partner_id,
                partner_id: r.partner_id,
                title: r.partner_name || "",
                meta: this._countLabel(inStock) + " " + labels.inStorageWord +
                    " - " + this._countLabel(atCustomer) + " " + labels.atCustomerWord,
            };
        });
    }

    _stateLines(data) {
        const byState = data.contracts_by_state || {};
        const order = [
            ["draft", _t("Brouillon")],
            ["confirmed", _t("Confirmé")],
            ["in_progress", _t("En cours")],
            ["completed", _t("Terminé")],
            ["cancelled", _t("Annulé")],
        ];
        return order.map(([key, label]) => ({
            key: key,
            label: label,
            count_label: this._countLabel(byState[key] || 0),
        }));
    }

    _prepare(data) {
        const prepared = Object.assign({}, data);
        prepared.installations_7d_label = this._countLabel(data.installations_planned_next_7_days);
        prepared.corrective_open_label = this._countLabel(data.corrective_open_count);
        prepared.boxes_in_storage_label = this._countLabel(data.boxes_in_storage_count);
        prepared.boxes_at_customer_label = this._countLabel(data.boxes_at_customer_count);
        prepared.renewals_label = this._countLabel(data.contracts_to_renew_count);
        prepared.draft_invoices_label = this._countLabel(data.season_draft_invoices_count);
        prepared.draft_amount_label = this._amountLabel(data.season_draft_invoices_amount);
        prepared.generated_at_label = this._shortDateTime(data.generated_at);
        prepared.installation_lines = this._visitLines(data.installation_visits_next_7_days);
        prepared.corrective_lines = this._visitLines(data.corrective_open_visits);
        prepared.renewal_lines = this._renewalLines(data.contracts_to_renew);
        prepared.partner_box_lines = this._partnerBoxLines(data.boxes_by_partner);
        prepared.state_lines = this._stateLines(data);
        prepared.has_installations = prepared.installation_lines.length > 0;
        prepared.has_correctives = prepared.corrective_lines.length > 0;
        prepared.has_renewals = prepared.renewal_lines.length > 0;
        prepared.has_partner_boxes = prepared.partner_box_lines.length > 0;
        return prepared;
    }

    _openList(resModel, domain, name) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            domain: domain || [],
            view_mode: "list,form",
            target: "current",
            name: name || resModel,
        });
    }

    _openRecord(resModel, resId, name) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            res_id: resId,
            view_mode: "form",
            target: "current",
            name: name || resModel,
        });
    }

    openInstallationsNext7() {
        const data = this.state.data || {};
        const start = data.generated_at || "";
        const end = start ? this._addDays(start, 7) : "";
        this._openList("hl.visit", [
            ["visit_type", "=", "installation"],
            ["state", "=", "planned"],
            ["date_planned", ">=", start],
            ["date_planned", "<=", end],
        ], _t("Visites"));
    }

    openCorrectiveOpen() {
        this._openList("hl.visit", [
            ["visit_type", "=", "corrective"],
            ["state", "=", "planned"],
        ], _t("Visites"));
    }

    openBoxesInStorage() {
        this._openList("hl.client_box",
            [["box_state", "=", "in_storage"]], _t("Cartons clients"));
    }

    openBoxesAtCustomer() {
        this._openList("hl.client_box",
            [["box_state", "=", "at_customer"]], _t("Cartons clients"));
    }

    openRenewals60() {
        const data = this.state.data || {};
        const start = String(data.generated_at || "").slice(0, 10);
        const end = start ? this._addDays(start, 60).slice(0, 10) : "";
        this._openList("hl.contract", [
            ["state", "in", ["confirmed", "in_progress", "completed"]],
            ["effective_season_end", ">=", start],
            ["effective_season_end", "<=", end],
        ], _t("Contrats de saison"));
    }

    openDraftInvoices() {
        this._openList("hl.contract", [
            "&",
            ["state", "in", ["confirmed", "in_progress"]],
            "|",
            ["deposit_invoice_id", "!=", false],
            ["balance_invoice_id", "!=", false],
        ], _t("Contrats de saison"));
    }

    openVisit(id) {
        this._openRecord("hl.visit", id, _t("Visite"));
    }

    openContract(id) {
        this._openRecord("hl.contract", id, _t("Contrat de saison"));
    }

    openPartnerBoxes(partnerId) {
        this._openList("hl.client_box",
            [["partner_id", "=", partnerId]], _t("Cartons clients"));
    }

    refresh() {
        this.load();
    }
}

HolidayLightingDashboard.template = "holiday_lighting_manager.Dashboard";

registry.category("actions").add("holiday_lighting_manager.dashboard", HolidayLightingDashboard);
