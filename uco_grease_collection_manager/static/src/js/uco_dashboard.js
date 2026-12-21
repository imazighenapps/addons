/** @odoo-module **/
import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// UCO Grease Collection dashboard (specification section 10).
// ONE rpc call: uco.pickup.get_dashboard_data() @api.model, with
// exactly the 13 frozen keys of section 10. All formatting (litres,
// prices €/L, delta %, today counts, month ranges for the clickable
// helpers) is precomputed HERE; the XML template only displays
// prepared labels. Per section 10 there is no automatic refresh:
// data is loaded on activation and reloaded by the refresh button.
export class UcoGreaseDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            error: false,
            data: false,
            labels: {
                title: _t("Tableau de bord — Huile usagée"),
                refresh: _t("Actualiser"),
                loading: _t("Chargement du tableau de bord..."),
                error: _t("Les données du tableau de bord ont échoué à se charger. Utilisez Actualiser pour réessayer."),
                litresMonth: _t("Litres validés ce mois"),
                monthWord: _t("mois courant"),
                deltaVsPrev: _t("vs mois précédent"),
                deltaStable: _t("inchangé"),
                pickupsToday: _t("Tournées du jour"),
                pickupsTodaySub: _t("enlèvement(s) planifié(s) ou enlevé(s) aujourd'hui"),
                pickupsTodayValidated: _t("validé(s) aujourd'hui"),
                containersFull48: _t("Contenants pleins > 48 h"),
                containersFullSub: _t("contenant(s) plein(s) oublié(s) chez le client"),
                refusalMonth: _t("Refus contamination ce mois"),
                refusalSub: _t("ligne(s) eau-déchets refusée(s)"),
                tankStock: _t("Stock total des cuves"),
                tankStockSub: _t("litres en cuve, toutes sociétés autorisées"),
                marginMonth: _t("Marge par litre ce mois"),
                marginSub: _t("prix de vente moyen − prix d'achat moyen (€/L)"),
                avgBuy: _t("Achat moyen"),
                avgSell: _t("Vente moyenne"),
                expiring30: _t("Contrats échéant < 30 jours"),
                expiringSub: _t("contrat(s) actif(s) à renouveler"),
                monthOf: _t("Mois"),
                litresWord: _t("L"),
                perLitreWord: _t("€/L"),
            },
        });
        onWillStart(() => this.load());
    }

    async load() {
        try {
            const raw = await this.orm.call(
                "uco.pickup", "get_dashboard_data", []);
            this.state.data = this._prepare(raw || {});
            this.state.error = false;
        } catch (e) {
            this.state.data = false;
            this.state.error = true;
        }
        this.state.loading = false;
    }

    _litresLabel(value) {
        return new Intl.NumberFormat(undefined, {
            minimumFractionDigits: 0,
            maximumFractionDigits: 1,
        }).format(Number(value) || 0);
    }

    _countLabel(value) {
        return new Intl.NumberFormat(undefined).format(Number(value) || 0);
    }

    _priceLabel(value) {
        return new Intl.NumberFormat(undefined, {
            minimumFractionDigits: 4,
            maximumFractionDigits: 4,
        }).format(Number(value) || 0);
    }

    _deltaLabel(value) {
        const pct = Number(value) || 0;
        const sign = pct > 0 ? "+" : "";
        const formatted = new Intl.NumberFormat(undefined, {
            minimumFractionDigits: 1,
            maximumFractionDigits: 1,
        }).format(pct);
        return sign + formatted + " %";
    }

    // "YYYY-MM" (server month) -> [start, endExclusive) datetime strings.
    _monthRange(monthKey) {
        const parts = String(monthKey || "").split("-");
        const year = Number(parts[0]) || 0;
        const month = (Number(parts[1]) || 1) - 1;
        const pad = (n) => String(n).padStart(2, "0");
        const start = year + "-" + pad(month + 1) + "-01 00:00:00";
        const next = new Date(Date.UTC(year, month + 1, 1));
        const end = next.getUTCFullYear() + "-" + pad(next.getUTCMonth() + 1) +
            "-01 00:00:00";
        return [start, end];
    }

    _todayString() {
        const now = new Date();
        const pad = (n) => String(n).padStart(2, "0");
        return now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" +
            pad(now.getDate());
    }

    _prepare(data) {
        const prepared = Object.assign({}, data);
        const labels = this.state.labels;
        prepared.month_key_label = String(data.month_key || "");
        prepared.litres_month_label = this._litresLabel(data.total_litres_month);
        prepared.litres_prev_label = this._litresLabel(data.total_litres_prev_month);
        prepared.delta_label = this._deltaLabel(data.litres_delta_pct);
        const delta = Number(data.litres_delta_pct) || 0;
        prepared.has_delta = delta !== 0;
        prepared.delta_is_up = delta > 0;
        prepared.delta_class = delta > 0 ? "text-success" : (delta < 0 ? "text-danger" : "text-muted");
        prepared.delta_word = prepared.has_delta ? labels.deltaVsPrev : labels.deltaStable;
        prepared.pickups_today_label = this._countLabel(data.pickups_today_count);
        prepared.pickups_today_validated_label = this._countLabel(data.pickups_today_validated_count);
        prepared.containers_full_label = this._countLabel(data.containers_full_over_48h_count);
        prepared.refusals_label = this._countLabel(data.contamination_refusals_month_count);
        prepared.tank_stock_label = this._litresLabel(data.total_tank_stock_litres);
        prepared.margin_label = this._priceLabel(data.margin_per_litre_month);
        prepared.avg_buy_label = this._priceLabel(data.avg_buy_price_per_litre_month);
        prepared.avg_sell_label = this._priceLabel(data.avg_sell_price_per_litre_month);
        prepared.expiring_label = this._countLabel(data.contracts_expiring_30d_count);
        const range = this._monthRange(data.month_key);
        prepared.month_start = range[0];
        prepared.month_end = range[1];
        prepared.today = this._todayString();
        return prepared;
    }

    _openList(resModel, domain, viewMode, name) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            domain: domain || [],
            view_mode: viewMode || "list,form",
            target: "current",
            name: name || resModel,
        });
    }

    _monthValidatedDomain() {
        const data = this.state.data || {};
        return [
            ["state", "=", "validated"],
            ["validated_at", ">=", data.month_start || false],
            ["validated_at", "<", data.month_end || false],
        ];
    }

    openLitresMonth() {
        this._openList("uco.pickup", this._monthValidatedDomain(),
            "list,kanban,calendar,form", _t("Enlèvements"));
    }

    openPickupsToday() {
        const data = this.state.data || {};
        this._openList("uco.pickup", [
            ["scheduled_date", "=", data.today || false],
            ["state", "in", ["planned", "collected"]],
        ], "list,kanban,calendar,form", _t("Enlèvements"));
    }

    openContainersFull48() {
        this._openList("uco.container", [
            ["status", "=", "full"],
        ], "list,kanban,form", _t("Contenants"));
    }

    openRefusalsMonth() {
        const data = this.state.data || {};
        this._openList("uco.pickup.line", [
            ["is_refusal", "=", true],
            ["pickup_id.state", "=", "validated"],
            ["pickup_id.validated_at", ">=", data.month_start || false],
            ["pickup_id.validated_at", "<", data.month_end || false],
        ], "list,form", _t("Lignes d'enlèvement"));
    }

    openTankStock() {
        this._openList("uco.depot.tank", [], "list,form", _t("Cuves"));
    }

    openMarginMonth() {
        const data = this.state.data || {};
        this._openList("uco.refiner.sale", [
            ["state", "=", "confirmed"],
            ["sale_date", ">=", String(data.month_start || "").slice(0, 10)],
            ["sale_date", "<", String(data.month_end || "").slice(0, 10)],
        ], "list,form", _t("Ventes raffineur"));
    }

    openExpiringContracts() {
        this._openList("uco.contract", [
            ["state", "=", "active"],
            ["is_expiring_soon", "=", true],
        ], "list,form", _t("Contrats"));
    }

    refresh() {
        this.load();
    }
}

UcoGreaseDashboard.template = "uco_grease_collection_manager.Dashboard";

registry.category("actions").add("uco_grease_collection_manager.dashboard", UcoGreaseDashboard);
