/** @odoo-module **/
import { Component, useState, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class ClinicDashboard extends Component {
    setup() {
        this.state = useState({
            loading: true,
            date: "",
            labels: {
                title: _t("Clinic Dashboard"),
                refresh: _t("Refresh"),
                loading: _t("Loading today's activity…"),
                today: _t("Appointments today"),
                waiting_now: _t("Waiting now"),
                completed: _t("Completed today"),
                next7: _t("Next 7 days"),
                patients: _t("Patients file"),
                vaccinations: _t("Vaccinations due (30d)"),
                waiting_room: _t("Waiting room"),
                no_waiting: _t("No patient waiting right now."),
                todays: _t("Today's appointments"),
                no_today: _t("No appointments scheduled today."),
                time: _t("Time"),
                patient: _t("Patient"),
                doctor: _t("Doctor"),
                reason: _t("Reason"),
                status: _t("Status"),
                check_in: _t("Check in"),
                start: _t("Start"),
                open: _t("Open"),
                revenue: _t("Revenue invoiced today"),
                open_patients: _t("Open patients file"),
                revenue_week: _t("Revenue (7 days)"),
                per_doctor: _t("Today by doctor"),
                followups_due: _t("Follow-ups due"),
                pending_exams: _t("Pending exams (>7 days)"),
                vaccinations_due: _t("Vaccinations due"),
                low_stock: _t("Low stock"),
                no_shows: _t("No-shows this month"),
                book: _t("Book"),
                allergy: _t("Allergy"),
                nothing: _t("Nothing to show"),
            },
            stats: {
                today_count: 0,
                waiting_count: 0,
                completed_today: 0,
                next_7_days: 0,
                revenue_today: 0,
                patients_total: 0,
                vaccinations_due: 0,
            },
            today: [],
            waiting: [],
            revenue_week: [],
            revenue_max: 1,
            per_doctor: [],
            followups_due: [],
            pending_exams: [],
            vaccinations_due_list: [],
            low_stock: [],
        });
        this._load();
        this._timer = setInterval(() => this._load(), 30000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async _load() {
        try {
            const data = await this.env.services.orm.call(
                "clinic.appointment", "get_dashboard_data", []);
            this.state.stats = data.stats || this.state.stats;
            this.state.today = data.today || [];
            this.state.waiting = data.waiting || [];
            this.state.revenue_week = data.revenue_week || [];
            this.state.revenue_max = Math.max(1, ...this.state.revenue_week.map((d) => d.amount || 0));
            this.state.per_doctor = data.per_doctor || [];
            this.state.followups_due = data.followups_due || [];
            this.state.pending_exams = data.pending_exams || [];
            this.state.vaccinations_due_list = data.vaccinations_due_list || [];
            this.state.low_stock = data.low_stock || [];
            this.state.date = data.date || "";
        } catch (e) {
            // Keep the last known data on transient RPC errors.
        }
        this.state.loading = false;
    }

    openAppointment(id) {
        this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: "clinic.appointment",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }

    openPatientList() {
        this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: "clinic.patient",
            view_mode: "list,form",
            target: "current",
        });
    }

    async checkIn(id) {
        await this.env.services.orm.call(
            "clinic.appointment", "action_check_in", [[id]]);
        this._load();
    }

    async startConsultation(id) {
        await this.env.services.orm.call(
            "clinic.appointment", "action_start_consultation", [[id]]);
        this._load();
    }

    openRecord(model, id) {
        this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }

    async bookFollowup(id) {
        await this.env.services.orm.call(
            "clinic.consultation", "action_book_followup", [[id]]);
        this._load();
    }
}
ClinicDashboard.template = "clinic.Dashboard";

registry.category("actions").add("clinic_dashboard", ClinicDashboard);
