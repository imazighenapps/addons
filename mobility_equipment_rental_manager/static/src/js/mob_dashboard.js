/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// Mobility Rental OWL dashboard (specification section 8).
// ONE rpc call: mob.equipment.get_dashboard_data().
// All formatting (amounts via Intl.NumberFormat, count labels, list line
// labels) is precomputed HERE; the XML template only interpolates.
export class MobilityDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            error: false,
            data: false,
            labels: {
                title: _t("Mobility Rental Dashboard"),
                period: _t("Period"),
                refresh: _t("Refresh"),
                loading: _t("Loading dashboard..."),
                error: _t("Dashboard data could not be loaded. Use Refresh to try again."),
                available: _t("Available"),
                atCustomer: _t("At Customers"),
                inMaintenance: _t("In Maintenance"),
                inDecontamination: _t("In Decontamination"),
                retired: _t("Retired"),
                deliveriesDueToday: _t("Deliveries Due Today"),
                lateDeliveries: _t("Late Deliveries"),
                maintenancesDue: _t("Maintenances Due"),
                maintenancesOverdue: _t("overdue"),
                contractsExpiring: _t("Contracts Expiring within 30 Days"),
                monthlyDraftRevenue: _t("Monthly Rental Revenue (Draft Invoices)"),
                dueTodayTitle: _t("Deliveries due today"),
                lateTitle: _t("Late deliveries"),
                maintenancesTitle: _t("Maintenances due"),
                expiringTitle: _t("Contracts expiring within 30 days"),
                none: _t("Nothing here."),
                equipmentWord: _t("equipment"),
                daysLate: _t("day(s) late"),
                perMonth: _t("per month"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const raw = await this.orm.call(
                "mob.equipment", "get_dashboard_data", []);
            this.state.data = this._prepare(raw || {});
            this.state.error = false;
        } catch (e) {
            this.state.data = false;
            this.state.error = true;
        }
        this.state.loading = false;
    }

    _money(value, currencyCode, symbol) {
        const amount = Number(value) || 0;
        if (currencyCode) {
            try {
                return new Intl.NumberFormat(undefined, {
                    style: "currency",
                    currency: currencyCode,
                }).format(amount);
            } catch (e) {
                // Fall through to plain formatting with the symbol.
            }
        }
        const formatted = new Intl.NumberFormat(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        }).format(amount);
        return symbol ? formatted + " " + symbol : formatted;
    }

    _countLabel(value) {
        const count = Number(value) || 0;
        return count > 50 ? "50+" : String(count);
    }

    _addDays(dateString, days) {
        const parts = String(dateString || "").split("-");
        const year = Number(parts[0]) || 0;
        const month = (Number(parts[1]) || 1) - 1;
        const day = Number(parts[2]) || 1;
        const date = new Date(Date.UTC(year, month, day));
        date.setUTCDate(date.getUTCDate() + days);
        const y = date.getUTCFullYear();
        const m = String(date.getUTCMonth() + 1).padStart(2, "0");
        const d = String(date.getUTCDate()).padStart(2, "0");
        return y + "-" + m + "-" + d;
    }

    _typeLabel(value) {
        const labels = {
            preventive: _t("Preventive maintenance"),
            repair: _t("Repair"),
            exchange: _t("Exchange"),
        };
        return labels[value] || value || "";
    }

    _prepare(data) {
        const prepared = Object.assign({}, data);
        prepared.available_label = this._countLabel(data.equipment_available_count);
        prepared.at_customer_label = this._countLabel(data.equipment_at_customer_count);
        prepared.in_maintenance_label = this._countLabel(data.equipment_in_maintenance_count);
        prepared.in_decontamination_label = this._countLabel(
            data.equipment_in_decontamination_count);
        prepared.retired_label = this._countLabel(data.equipment_retired_count);
        prepared.due_today_label = this._countLabel(data.deliveries_due_today_count);
        prepared.late_label = this._countLabel(
            (data.late_deliveries || []).length && data.deliveries_late_count !== undefined
                ? data.deliveries_late_count
                : (data.late_deliveries || []).length);
        prepared.maint_due_label = this._countLabel(data.maintenances_due_count);
        prepared.maint_overdue_label = this._countLabel(data.maintenances_overdue_count);
        prepared.expiring_label = this._countLabel(data.contracts_expiring_30d_count);
        prepared.revenue_label = this._money(
            data.monthly_draft_revenue, data.currency_code, data.currency_symbol);
        prepared.draft_count_label = this._countLabel(data.monthly_draft_count);

        prepared.deliveries_due_today_lines = (data.deliveries_due_today || []).map((d) => ({
            key: "due-" + d.delivery_id,
            delivery_id: d.delivery_id,
            title: d.name || "",
            partner: d.partner_name || "",
            meta: [
                d.planned_date,
                d.technician_name,
                (Number(d.equipment_count) || 0) + " " + this.state.labels.equipmentWord,
            ].filter(Boolean).join(" - "),
        }));

        prepared.late_lines = (data.late_deliveries || []).map((d) => ({
            key: "late-" + d.delivery_id,
            delivery_id: d.delivery_id,
            title: d.name || "",
            partner: d.partner_name || "",
            meta: [
                d.planned_date,
                (Number(d.days_late) || 0) + " " + this.state.labels.daysLate,
                d.technician_name,
            ].filter(Boolean).join(" - "),
        }));

        prepared.maintenances_due_lines = (data.maintenances_due || []).map((m) => ({
            key: "maint-" + m.maintenance_id,
            maintenance_id: m.maintenance_id,
            title: m.equipment_serial || m.name || "",
            partner: m.partner_name || "",
            meta: [
                m.name,
                this._typeLabel(m.maintenance_type),
                m.scheduled_date,
            ].filter(Boolean).join(" - "),
        }));

        prepared.contracts_expiring_lines = (data.contracts_expiring_30d || []).map((c) => ({
            key: "contract-" + c.contract_id,
            contract_id: c.contract_id,
            title: c.name || "",
            partner: c.partner_name || "",
            meta: [
                c.end_date,
                this._money(c.monthly_total, data.currency_code, data.currency_symbol) + " " + this.state.labels.perMonth,
            ].filter(Boolean).join(" - "),
        }));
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

    openEquipment(status) {
        this._openList("mob.equipment", [["status", "=", status]], _t("Equipment"));
    }

    openDeliveriesDueToday() {
        const today = this.state.data ? this.state.data.today : "";
        const tomorrow = today ? this._addDays(today, 1) : "";
        this._openList("mob.delivery", [
            ["state", "=", "planned"],
            ["planned_date", ">=", today + " 00:00:00"],
            ["planned_date", "<", tomorrow + " 00:00:00"],
        ], _t("Deliveries"));
    }

    openLateDeliveries() {
        const today = this.state.data ? this.state.data.today : "";
        this._openList("mob.delivery", [
            ["state", "=", "planned"],
            ["planned_date", "<", today + " 00:00:00"],
        ], _t("Deliveries"));
    }

    openMaintenancesDue() {
        const today = this.state.data ? this.state.data.today : "";
        this._openList("mob.maintenance", [
            ["state", "in", ["planned", "in_progress"]],
            ["scheduled_date", "<=", today],
        ], _t("Maintenances"));
    }

    openContractsExpiring() {
        const today = this.state.data ? this.state.data.today : "";
        const limit = today ? this._addDays(today, 30) : "";
        this._openList("mob.contract", [
            ["state", "=", "active"],
            ["end_date", "!=", false],
            ["end_date", ">=", today],
            ["end_date", "<=", limit],
        ], _t("Contracts"));
    }

    openMonthlyDrafts() {
        const period = this.state.data ? this.state.data.period_current : "";
        this._openList("mob.billing.period", [
            ["period", "=", period],
            ["invoice_id", "!=", false],
        ], _t("Monthly Billing"));
    }

    openDelivery(id) {
        this._openRecord("mob.delivery", id, _t("Delivery"));
    }

    openMaintenance(id) {
        this._openRecord("mob.maintenance", id, _t("Maintenance"));
    }

    openContract(id) {
        this._openRecord("mob.contract", id, _t("Rental Contract"));
    }

    refresh() {
        this.load();
    }
}

MobilityDashboard.template = "mobility_rental.Dashboard";

registry.category("actions").add("mobility_rental_dashboard", MobilityDashboard);
