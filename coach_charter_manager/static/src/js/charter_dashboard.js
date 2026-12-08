/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class CharterDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Charter dashboard"),
                available: _t("Vehicles available"),
                on_trip: _t("Vehicles on trip"),
                quotes: _t("Open quotes"),
                revenue: _t("Invoiced this month"),
                activity: _t("Trips, last 14 days"),
                today: _t("Trips today"),
                maintenance: _t("Maintenance / paperwork due"),
                licence: _t("Driver licences expiring (90 days)"),
                none: _t("Nothing here."),
                passengers: _t("passengers"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const data = await this.orm.call(
                "charter.trip", "get_dashboard_data", []);
            const maxActivity = Math.max(1, ...data.activity.map((a) => a.count));
            data.activity = data.activity.map((day) => ({
                ...day,
                height: Math.max(2, Math.round((day.count / maxActivity) * 110)),
            }));
            data.revenue_label = data.revenue_month.toFixed(0);
            data.trips_today = data.trips_today.map((t) => ({
                ...t, total_label: t.total.toFixed(2),
            }));
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openTrip(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "charter.trip",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
CharterDashboard.template = "coach_charter_manager.Dashboard";

registry.category("actions").add("charter_dashboard", CharterDashboard);
