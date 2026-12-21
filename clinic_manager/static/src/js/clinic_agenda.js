/** @odoo-module **/
import { Component, useState, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

const DAY_START = 8;
const DAY_END = 19;
const PX_PER_HOUR = 56;
const BODY_HEIGHT = (DAY_END - DAY_START) * PX_PER_HOUR;

function pad(n) {
    return String(n).padStart(2, "0");
}
function fmtDT(d) {
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:00`;
}
function mondayOf(date) {
    const d = new Date(date);
    const diff = (d.getDay() + 6) % 7;
    d.setDate(d.getDate() - diff);
    d.setHours(0, 0, 0, 0);
    return d;
}

export class ClinicAgenda extends Component {
    setup() {
        this.bodyHeight = BODY_HEIGHT;
        this.halfHour = PX_PER_HOUR / 2;
        this.state = useState({
            loading: true,
            weekOffset: 0,
            days: [],
            hours: [],
            appointments: [],
            doctors: [],
            doctorFilter: 0,
            labels: {
                title: _t("Agenda"),
                today: _t("Today"),
                previous: _t("Previous week"),
                next: _t("Next week"),
                all_doctors: _t("All doctors"),
            },
        });
        for (let h = DAY_START; h < DAY_END; h++) {
            this.state.hours.push({
                hour: h,
                label: `${pad(h)}:00`,
                top: (h - DAY_START) * PX_PER_HOUR,
            });
        }
        this._loadDoctors();
        this._load();
        this._timer = setInterval(() => this._load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    _weekStart() {
        const base = mondayOf(new Date());
        base.setDate(base.getDate() + this.state.weekOffset * 7);
        return base;
    }

    _buildDays() {
        const start = this._weekStart();
        const days = [];
        for (let i = 0; i < 7; i++) {
            const d = new Date(start);
            d.setDate(start.getDate() + i);
            days.push({
                index: i,
                iso: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`,
                label: d.toLocaleDateString([], { weekday: "short" }),
                dayNum: d.getDate(),
                isToday: d.toDateString() === new Date().toDateString(),
            });
        }
        this.state.days = days;
        return start;
    }

    async _loadDoctors() {
        try {
            this.state.doctors = await this.env.services.orm.searchRead(
                "res.users", [["share", "=", false]], ["name"], { limit: 50, order: "name" });
        } catch (e) {
            this.state.doctors = [];
        }
    }

    async _load() {
        const start = this._buildDays();
        const end = new Date(start);
        end.setDate(start.getDate() + 7);
        const domain = [
            ["date_start", ">=", fmtDT(start)],
            ["date_start", "<", fmtDT(end)],
            ["status", "!=", "cancelled"],
        ];
        if (this.state.doctorFilter) {
            domain.push(["doctor_id", "=", this.state.doctorFilter]);
        }
        try {
            const rows = await this.env.services.orm.searchRead(
                "clinic.appointment", domain,
                ["patient_id", "doctor_id", "date_start", "date_end", "status", "appointment_type"],
                { order: "date_start" });
            this.state.appointments = rows.map((r) => {
                const s = new Date(r.date_start.replace(" ", "T"));
                const e = new Date((r.date_end || r.date_start).replace(" ", "T"));
                const dayIndex = Math.floor((new Date(s.getFullYear(), s.getMonth(), s.getDate()) - new Date(start.getFullYear(), start.getMonth(), start.getDate())) / 86400000);
                const topMin = Math.max(0, (s.getHours() * 60 + s.getMinutes()) - DAY_START * 60);
                const heightMin = Math.max(15, (e - s) / 60000);
                return {
                    id: r.id,
                    dayIndex,
                    top: (topMin / 60) * PX_PER_HOUR,
                    height: Math.max(28, (heightMin / 60) * PX_PER_HOUR),
                    showDoctor: heightMin >= 45,
                    time: `${pad(s.getHours())}:${pad(s.getMinutes())}`,
                    patient: r.patient_id ? r.patient_id[1] : "",
                    doctor: r.doctor_id ? r.doctor_id[1] : "",
                    status: r.status,
                };
            });
        } catch (e) {
            this.state.appointments = [];
        }
        this.state.loading = false;
    }

    statusClass(status) {
        const map = {
            scheduled: "bg-primary",
            arrived: "bg-warning text-dark",
            in_consultation: "bg-success",
            done: "bg-secondary",
            no_show: "bg-danger",
        };
        return map[status] || "bg-primary";
    }

    appointmentsOfDay(index) {
        return this.state.appointments.filter((a) => a.dayIndex === index);
    }

    prevWeek() {
        this.state.weekOffset -= 1;
        this._load();
    }

    nextWeek() {
        this.state.weekOffset += 1;
        this._load();
    }

    goToday() {
        this.state.weekOffset = 0;
        this._load();
    }

    onDoctorChange(ev) {
        this.state.doctorFilter = parseInt(ev.target.value || "0", 10);
        this._load();
    }

    slotClick(dayIso, hour, half) {
        const start = new Date(`${dayIso}T${pad(hour)}:${half ? "30" : "00"}:00`);
        const end = new Date(start.getTime() + 30 * 60000);
        const context = {
            default_date_start: fmtDT(start),
            default_date_end: fmtDT(end),
        };
        if (this.state.doctorFilter) {
            context.default_doctor_id = this.state.doctorFilter;
        }
        this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: "clinic.appointment",
            view_mode: "form",
            target: "current",
            context,
        });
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
}
ClinicAgenda.template = "clinic.Agenda";

registry.category("actions").add("clinic_agenda", ClinicAgenda);
