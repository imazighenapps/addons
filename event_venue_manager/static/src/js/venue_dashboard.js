/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class VenueDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Venue dashboard"),
                spaces: _t("Spaces"),
                upcoming30: _t("Events next 30 days"),
                holds: _t("Holds expiring (48h)"),
                due: _t("Payments due (14 days)"),
                revenue: _t("Invoiced this month"),
                activity: _t("Events, last 14 days"),
                upcoming: _t("Upcoming events"),
                expiring: _t("Holds expiring soon"),
                milestones: _t("Payments coming due"),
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
                "venue.booking", "get_dashboard_data", []);
            const maxActivity = Math.max(1, ...data.activity.map((a) => a.count));
            data.activity = data.activity.map((day) => ({
                ...day,
                height: Math.max(2, Math.round((day.count / maxActivity) * 110)),
            }));
            data.revenue_label = data.revenue_month.toFixed(0);
            data.due_label = data.milestones_due_total.toFixed(0);
            data.upcoming = data.upcoming.map((b) => ({ ...b, total_label: b.total.toFixed(2) }));
            data.holds_expiring = data.holds_expiring.map((b) => ({ ...b, total_label: b.total.toFixed(2) }));
            data.milestones_due = data.milestones_due.map((m) => ({ ...m, amount_label: m.amount.toFixed(2) }));
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openBooking(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "venue.booking",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
VenueDashboard.template = "event_venue_manager.Dashboard";

registry.category("actions").add("venue_dashboard", VenueDashboard);
