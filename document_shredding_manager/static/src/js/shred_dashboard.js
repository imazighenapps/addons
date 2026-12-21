/** @odoo-module **/
import { Component, useState, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class ShredDashboard extends Component {
    setup() {
        this.state = useState({
            loading: true,
            error: false,
            date: "",
            company: "",
            companyLabel: _t("Company"),
            labels: {
                title: _t("Document Shredding Dashboard"),
                refresh: _t("Refresh"),
                loading: _t("Loading today's shredding activity…"),
                error: _t("Data could not be loaded. It will be retried automatically."),
                routes_today: _t("Routes today"),
                collections_today: _t("Collections today"),
                overdue: _t("Overdue"),
                containers_at_customers: _t("Containers at customers"),
                seal_mismatches: _t("Seal mismatches"),
                batches_pending: _t("Batches pending"),
                certificates_month: _t("Certificates this month"),
                revenue_month: _t("Revenue this month"),
                activity_14: _t("Activity — last 14 days"),
                today_collections: _t("Today's collections"),
                no_today: _t("No collections scheduled today."),
                collection: _t("Collection"),
                site: _t("Service point"),
                customer: _t("Customer"),
                status: _t("Status"),
                open: _t("Open"),
                seal_alerts: _t("Seal alerts"),
                no_seal_alerts: _t("No seal mismatch to resolve."),
                pending_batches: _t("Batches pending destruction"),
                no_batches: _t("No batch waiting for destruction."),
                date_label: _t("Date"),
                batch: _t("Batch"),
                no_activity: _t("No activity in the last 14 days."),
            },
            counts: {
                routes_today: 0,
                collections_today: 0,
                overdue: 0,
                containers_at_customers: 0,
                seal_mismatches: 0,
                batches_pending: 0,
                certificates_month: 0,
            },
            revenueLabel: "",
            todayCollections: [],
            sealAlerts: [],
            pendingBatches: [],
            activity: [],
        });
        this._load();
        this._timer = setInterval(() => this._load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async _load() {
        try {
            const data = await this.env.services.orm.call(
                "shred.collection", "get_dashboard_data", []);
            this._applyData(data || {});
            this.state.error = false;
        } catch (e) {
            // Keep the last known data on transient RPC errors.
            this.state.error = true;
        }
        this.state.loading = false;
    }

    refresh() {
        this.state.loading = true;
        this._load();
    }

    _applyData(data) {
        const counts = data.counts || {};
        this.state.counts = {
            routes_today: counts.routes_today || 0,
            collections_today: counts.collections_today || 0,
            overdue: counts.overdue || 0,
            containers_at_customers: counts.containers_at_customers || 0,
            seal_mismatches: counts.seal_mismatches || 0,
            batches_pending: counts.batches_pending || 0,
            certificates_month: counts.certificates_month || 0,
        };
        this.state.date = data.date || "";
        this.state.company = data.company || "";
        const revenue = typeof data.revenue_month === "number" ? data.revenue_month : 0;
        const currency = data.currency || "";
        this.state.revenueLabel = currency ? (currency + " " + revenue.toFixed(2)) : revenue.toFixed(2);

        const statusLabels = {
            planned: _t("Planned"),
            collected: _t("Collected"),
            received: _t("Received"),
            destroyed: _t("Destroyed"),
            cancelled: _t("Cancelled"),
        };
        this.state.todayCollections = (data.today_collections || []).map((item, index) => ({
            key: (item.id || "today") + "-" + index,
            id: item.id || 0,
            name: item.name || "-",
            site: item.site || "-",
            partner: item.partner || "-",
            status: item.status || "",
            statusLabel: statusLabels[item.status] || item.status || "-",
        }));

        this.state.sealAlerts = (data.seal_alerts || []).map((item, index) => ({
            key: (item.id || "seal") + "-" + index,
            id: item.id || 0,
            collection: item.collection || "-",
            site: item.site || "-",
        }));

        this.state.pendingBatches = (data.pending_batches || []).map((item, index) => ({
            key: (item.id || "batch") + "-" + index,
            id: item.id || 0,
            name: item.name || "-",
            date: item.date || "-",
        }));

        const activity = data.activity || [];
        let maxCount = 1;
        for (const item of activity) {
            const value = item.count || 0;
            if (value > maxCount) {
                maxCount = value;
            }
        }
        this.state.activity = activity.map((item, index) => {
            const value = item.count || 0;
            let height = Math.round((value / maxCount) * 110);
            if (height < 4) {
                height = 4;
            }
            return {
                key: (item.label || "day") + "-" + index,
                label: item.label || "-",
                count: value,
                heightStyle: "height:" + height + "px",
                title: (item.label || "-") + ": " + value,
            };
        });
    }

    openCollection(id) {
        this.openRecord("shred.collection", id);
    }

    openBatch(id) {
        this.openRecord("shred.destruction.batch", id);
    }

    openRecord(model, id) {
        if (!id) {
            return;
        }
        this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
ShredDashboard.template = "shred.Dashboard";

registry.category("actions").add("shred_dashboard", ShredDashboard);
