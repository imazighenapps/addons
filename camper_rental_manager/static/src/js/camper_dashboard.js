/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class CamperDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Rental dashboard"),
                available: _t("Available vehicles"),
                rented: _t("Rented out"),
                cleaning: _t("To clean"),
                utilization: _t("Fleet utilization"),
                revenue: _t("Invoiced this month"),
                activity: _t("Pickups, last 14 days"),
                pickups: _t("Pickups today"),
                returns: _t("Returns today"),
                overdue: _t("Overdue returns"),
                maintenance: _t("Maintenance / paperwork due"),
                none: _t("Nothing here."),
                days: _t("d late"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const data = await this.orm.call(
                "camper.rental", "get_dashboard_data", []);
            const maxActivity = Math.max(1, ...data.activity.map((a) => a.count));
            data.activity = data.activity.map((day) => ({
                ...day,
                height: Math.max(2, Math.round((day.count / maxActivity) * 110)),
            }));
            data.revenue_label = data.revenue_month.toFixed(0);
            data.utilization_label = Math.round(data.utilization) + "%";
            data.pickups_today = data.pickups_today.map((r) => ({
                ...r, total_label: r.total.toFixed(2),
            }));
            data.returns_today = data.returns_today.map((r) => ({
                ...r, total_label: r.total.toFixed(2),
            }));
            data.overdue = data.overdue.map((r) => ({
                ...r, total_label: r.total.toFixed(2),
            }));
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openRental(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "camper.rental",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
CamperDashboard.template = "camper_rental_manager.Dashboard";

registry.category("actions").add("camper_dashboard", CamperDashboard);
