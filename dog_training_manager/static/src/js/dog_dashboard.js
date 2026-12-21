/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class DogDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Training dashboard"),
                upcoming: _t("Upcoming sessions"),
                waitlist: _t("Waiting-list registrations"),
                vaccine: _t("Vaccinations due (30 days)"),
                revenue: _t("Invoiced this month"),
                activity: _t("Sessions, last 14 days"),
                next: _t("Next sessions"),
                stays: _t("Dogs in board & train"),
                vaccine_list: _t("Vaccination due soon"),
                alerts: _t("Reactivity alerts"),
                none: _t("Nothing here."),
                booked: _t("booked"),
                days: _t("days"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const data = await this.orm.call(
                "dog.session", "get_dashboard_data", []);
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
            res_model: "dog.session",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }

    openDog(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dog.dog",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }

    openStay(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dog.stay",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
DogDashboard.template = "dog_training_manager.Dashboard";

registry.category("actions").add("dog_dashboard", DogDashboard);
