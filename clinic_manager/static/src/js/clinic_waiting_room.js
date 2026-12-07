/** @odoo-module **/
import { Component, useState, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class ClinicWaitingRoom extends Component {
    setup() {
        this.state = useState({
            date: "",
            company: "",
            now_serving: null,
            waiting: [],
            clock: this._timeNow(),
            labels: {
                title: _t("Waiting Room"),
                now_serving: _t("Now Serving"),
                next_patients: _t("Next patients"),
                no_one: _t("No patient in consultation right now"),
                no_waiting: _t("No patient waiting right now."),
                welcome: _t("Welcome to our clinic"),
                estimated: _t("please wait here"),
                ticket: _t("Ticket"),
            },
        });
        this._load();
        this._dataTimer = setInterval(() => this._load(), 15000);
        this._clockTimer = setInterval(() => {
            this.state.clock = this._timeNow();
        }, 1000);
        onWillUnmount(() => {
            clearInterval(this._dataTimer);
            clearInterval(this._clockTimer);
        });
    }

    _timeNow() {
        const now = new Date();
        return now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }

    async _load() {
        try {
            const data = await this.env.services.orm.call(
                "clinic.appointment", "get_waiting_room_data", []);
            this.state.date = data.date || "";
            this.state.company = data.company || "";
            this.state.now_serving = data.now_serving || null;
            this.state.waiting = data.waiting || [];
        } catch (e) {
            // Keep the last display on transient RPC errors.
        }
    }
}
ClinicWaitingRoom.template = "clinic.WaitingRoom";

registry.category("actions").add("clinic_waiting_room", ClinicWaitingRoom);
