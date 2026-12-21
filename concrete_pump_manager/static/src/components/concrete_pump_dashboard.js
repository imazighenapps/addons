/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

function fmt(n, digits) {
    const value = typeof n === "number" && isFinite(n) ? n : 0;
    return new Intl.NumberFormat(undefined, {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
    }).format(value);
}

function shortIso(s) {
    return s ? s.slice(0, 16).replace("T", " ") : "-";
}

export class ConcretePumpDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Concrete pump dispatch dashboard"),
                refresh: _t("Refresh"),
                loading: _t("Loading"),
                load_failed: _t("Dashboard load failed. Use Refresh to retry."),
                period: _t("Utilization period"),
                today_totals: _t("Today's totals"),
                billable_today: _t("Billable hours today"),
                pumped_today: _t("Pumped today"),
                waiting_h_today: _t("Waiting billed today"),
                waiting_amt_today: _t("Waiting amount today"),
                signed_today: _t("Tickets signed today"),
                on_job_now: _t("On job now"),
                hours_left: _t("hours left"),
                todays_bookings: _t("Today's bookings"),
                week_bookings: _t("Bookings this week"),
                no_booking_today: _t("No booking today."),
                utilization: _t("Utilization (7 days)"),
                engine_hours: _t("Engine hours"),
                period_billable: _t("Billable hours (period)"),
                unsigned_title: _t("Unsigned tickets"),
                overdue: _t("Overdue"),
                no_unsigned: _t("Every ticket is signed."),
                status_available: _t("Available"),
                status_on_job: _t("On job"),
                status_workshop: _t("Workshop"),
                cubic_meters: _t("m3"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    statusLabel(code) {
        if (code === "on_job") {
            return this.state.labels.status_on_job;
        }
        if (code === "workshop") {
            return this.state.labels.status_workshop;
        }
        return this.state.labels.status_available;
    }

    enrichBookings(bookings) {
        return (bookings || []).map((b) => ({
            ...b,
            when_label: shortIso(b.start) + " - " + shortIso(b.end),
        }));
    }

    async load() {
        try {
            const data = await this.orm.call("concrete.pump", "get_dashboard_data", []);
            data.pumps = (data.pumps || []).map((p) => {
                const pct = typeof p.utilization_pct === "number" ? p.utilization_pct : 0;
                return {
                    ...p,
                    status_label: this.statusLabel(p.status),
                    remaining_label: fmt(p.remaining_hours, 2),
                    utilization_label: fmt(pct, 1),
                    utilization_bar: pct > 100 ? 100 : pct,
                    engine_label: fmt(p.engine_hours, 1),
                    period_billable_label: fmt(p.period_billable_hours, 2),
                    today_billable_label: fmt(p.today_billable_hours, 2),
                    today_bookings: this.enrichBookings(p.today_bookings),
                    week_bookings: this.enrichBookings(p.week_bookings),
                };
            });
            data.unsigned_tickets = (data.unsigned_tickets || []).map((t) => ({
                ...t,
                when_label: shortIso(t.pumping_start),
            }));
            const totals = data.today_totals || {};
            data.today_totals = {
                ...totals,
                billable_label: fmt(totals.billable_hours, 2),
                pumped_label: fmt(totals.pumped_m3, 1),
                waiting_h_label: fmt(totals.waiting_billable_hours, 2),
                waiting_amt_label: fmt(totals.waiting_amount, 2),
            };
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openBooking(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "concrete.booking",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }

    openIntervention(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "concrete.intervention",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }

    openPump(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "concrete.pump",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
ConcretePumpDashboard.template = "concrete_pump_manager.ConcretePumpDashboard";

registry.category("actions").add("ConcretePumpDashboard", ConcretePumpDashboard);
