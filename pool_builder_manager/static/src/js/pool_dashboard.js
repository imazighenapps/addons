/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class PoolDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Pool builder dashboard"),
                built: _t("Pools built"),
                in_progress: _t("Under construction"),
                quotes: _t("Open quotes"),
                due: _t("Payments due (14 days)"),
                revenue: _t("Invoiced this month"),
                activity: _t("Projects started, last 14 days"),
                building: _t("Under construction"),
                milestones: _t("Payments coming due"),
                warranty: _t("Warranties expiring (90 days)"),
                none: _t("Nothing here."),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const data = await this.orm.call(
                "pool.project", "get_dashboard_data", []);
            const maxActivity = Math.max(1, ...data.activity.map((a) => a.count));
            data.activity = data.activity.map((day) => ({
                ...day,
                height: Math.max(2, Math.round((day.count / maxActivity) * 110)),
            }));
            data.revenue_label = data.revenue_month.toFixed(0);
            data.due_label = data.milestones_due_total.toFixed(0);
            data.in_progress = data.in_progress.map((p) => ({
                ...p, total_label: p.total.toFixed(2),
            }));
            data.milestones_due = data.milestones_due.map((m) => ({
                ...m, amount_label: m.amount.toFixed(2),
            }));
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openProject(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "pool.project",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
PoolDashboard.template = "pool_builder_manager.Dashboard";

registry.category("actions").add("pool_dashboard", PoolDashboard);
