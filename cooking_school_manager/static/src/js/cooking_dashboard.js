/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class CookingDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Cooking dashboard"),
                upcoming: _t("Upcoming sessions"),
                waitlist: _t("Waiting-list registrations"),
                allergy: _t("Dietary alerts"),
                revenue: _t("Invoiced this month"),
                activity: _t("Sessions, last 14 days"),
                next: _t("Next sessions"),
                almost: _t("Almost full"),
                allergies: _t("Allergy alerts"),
                none: _t("Nothing here."),
                booked: _t("booked"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const data = await this.orm.call(
                "cooking.session", "get_dashboard_data", []);
            const maxActivity = Math.max(1, ...data.activity.map((a) => a.count));
            data.activity = data.activity.map((day) => ({
                ...day,
                height: Math.max(2, Math.round((day.count / maxActivity) * 110)),
            }));
            data.revenue_label = data.revenue_month.toFixed(0);
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openSession(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "cooking.session",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
CookingDashboard.template = "cooking_school_manager.Dashboard";

registry.category("actions").add("cooking_dashboard", CookingDashboard);
