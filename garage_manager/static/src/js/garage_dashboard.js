/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class GarageDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Workshop dashboard"),
                checked_in: _t("Checked in"),
                inspection: _t("In inspection"),
                estimate: _t("Awaiting approval"),
                repair: _t("In repair"),
                ready: _t("Ready for delivery"),
                delivered_month: _t("Delivered this month"),
                revenue: _t("Invoiced this month"),
                avg_duration: _t("Average repair time"),
                activity: _t("Check-ins, last 14 days"),
                ready_list: _t("Vehicles ready for delivery"),
                pending: _t("Estimates awaiting approval"),
                technicians: _t("Workshop load per technician"),
                none: _t("Nothing here."),
                days: _t("d"),
                hours: _t("h"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const data = await this.orm.call(
                "garage.repair.order", "get_dashboard_data", []);
            const maxActivity = Math.max(1, ...data.activity.map((a) => a.count));
            data.activity = data.activity.map((day) => ({
                ...day,
                height: Math.max(2, Math.round((day.count / maxActivity) * 110)),
            }));
            data.revenue_label = data.revenue_month.toFixed(0);
            data.avg_duration_label = data.avg_duration.toFixed(1);
            data.ready = data.ready.map((order) => ({
                ...order,
                total_label: order.total.toFixed(2),
            }));
            data.pending_estimates = data.pending_estimates.map((order) => ({
                ...order,
                total_label: order.total.toFixed(2),
            }));
            data.technicians = data.technicians.map((tech) => ({
                ...tech,
                width: Math.min(100, tech.count * 25),
            }));
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openOrder(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "garage.repair.order",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }

    openOrders(domain) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "garage.repair.order",
            view_mode: "list,form",
            domain,
            target: "current",
        });
    }
}
GarageDashboard.template = "garage_manager.Dashboard";

registry.category("actions").add("garage_dashboard", GarageDashboard);
