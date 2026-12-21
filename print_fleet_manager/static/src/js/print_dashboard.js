/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// PrintFleet OWL dashboard (specification section 8).
// ONE rpc call: print.meter.reading.get_dashboard_data().
// All formatting (amounts, numbers) happens HERE, never in the XML template.
export class PrintFleetDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            error: false,
            data: false,
            labels: {
                title: _t("Print Fleet Dashboard"),
                period: _t("Period"),
                activeMachines: _t("Active Machines"),
                missingReadings: _t("Missing Readings"),
                draftRevenue: _t("Draft Invoice Revenue"),
                anomalies: _t("Index Anomalies"),
                expiringContracts: _t("Contracts Expiring within 30 Days"),
                incompletePeriods: _t("Incomplete Billing Periods"),
                currentPeriod: _t("Current period"),
                noMissing: _t("No missing reading for the current period."),
                noAnomaly: _t("No anomaly on the current period."),
                noExpiring: _t("No contract expiring within 30 days."),
                refresh: _t("Refresh"),
                loading: _t("Loading dashboard..."),
                error: _t("Dashboard data could not be loaded. Use Refresh to try again."),
                missingTitle: _t("Devices without a reading"),
                anomalyTitle: _t("Flagged readings"),
                expiringTitle: _t("Expiring contracts"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const raw = await this.orm.call(
                "print.meter.reading", "get_dashboard_data", []);
            this.state.data = this._prepare(raw || {});
            this.state.error = false;
        } catch (e) {
            this.state.data = false;
            this.state.error = true;
        }
        this.state.loading = false;
    }

    _money(value, symbol) {
        const amount = new Intl.NumberFormat(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        }).format(Number(value) || 0);
        return symbol ? amount + " " + symbol : amount;
    }

    _number(value) {
        return new Intl.NumberFormat(undefined).format(Number(value) || 0);
    }

    _prepare(data) {
        const symbol = data.currency_symbol || "";
        const prepared = Object.assign({}, data);
        prepared.revenue_label = this._money(
            data.current_period_draft_revenue, symbol);
        prepared.machines_label = this._number(data.machines_active);
        prepared.missing_label = String(data.missing_current_count || 0);
        prepared.anomalies_label = String(data.anomalies_count || 0);
        prepared.expiring_label = String(data.contracts_expiring_30d_count || 0);
        prepared.incomplete_label = String(data.incomplete_periods_count || 0);

        prepared.missing_lines = (data.missing_current_devices || []).map((d) => ({
            key: "missing-" + d.device_id,
            device_id: d.device_id,
            label: [d.serial_number, d.brand_model, d.site_name]
                .filter(Boolean).join(" - "),
        }));
        prepared.anomaly_lines = (data.anomalies || []).map((a) => ({
            key: "anomaly-" + a.reading_id,
            label: [
                a.serial_number,
                a.period,
                "B&W " + this._number(a.pages_bw),
                "Color " + this._number(a.pages_color),
                _t("threshold") + " " + this._number(a.threshold),
            ].filter(Boolean).join(" - "),
        }));
        prepared.expiring_lines = (data.contracts_expiring || []).map((c) => ({
            key: "expiring-" + c.contract_id,
            label: [c.name, c.serial_number, c.site_name, c.end_date]
                .filter(Boolean).join(" - "),
        }));
        prepared.missing_ids = prepared.missing_lines.map((l) => l.device_id);
        prepared.expiring_ids = (data.contracts_expiring || []).map(
            (c) => c.contract_id);
        return prepared;
    }

    _open(resModel, domain, name) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            domain: domain || [],
            view_mode: "list,form",
            target: "current",
            name: name || resModel,
        });
    }

    openActiveMachines() {
        this._open("print.device", [["status", "=", "active"]], _t("Machines"));
    }

    openMissing() {
        const ids = this.state.data ? this.state.data.missing_ids : [];
        if (ids && ids.length) {
            this._open("print.device", [["id", "in", ids]], _t("Machines"));
        } else {
            this._open("print.meter.reading",
                [["period", "=", this.state.data.period_current]],
                _t("Meter Readings"));
        }
    }

    openRevenue() {
        this._open("print.billing.period",
            [["period", "=", this.state.data.period_current],
             ["invoice_id", "!=", false]],
            _t("Billing Periods"));
    }

    openAnomalies() {
        this._open("print.meter.reading",
            [["is_anomaly", "=", true],
             ["period", "=", this.state.data.period_current]],
            _t("Meter Readings"));
    }

    openExpiring() {
        const ids = this.state.data ? this.state.data.expiring_ids : [];
        if (ids && ids.length) {
            this._open("print.contract", [["id", "in", ids]], _t("Contracts"));
        } else {
            this._open("print.contract",
                [["state", "=", "active"], ["days_to_expiry", "!=", 0],
                 ["days_to_expiry", "<=", 30]],
                _t("Contracts"));
        }
    }

    openIncomplete() {
        this._open("print.billing.period",
            [["state", "=", "incomplete"]], _t("Billing Periods"));
    }

    refresh() {
        this.load();
    }
}

PrintFleetDashboard.template = "print_fleet.Dashboard";

registry.category("actions").add("print_fleet_dashboard", PrintFleetDashboard);
