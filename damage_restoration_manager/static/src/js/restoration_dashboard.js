/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class RestorationDashboard extends Component {
    setup() {
        this.state = useState({
            loading: true,
            loaded: false,
            error: "",
            labels: {
                title: _t("Tableau de bord restauration"),
                refresh: _t("Actualiser"),
                loading: _t("Chargement des données…"),
                unassigned: _t("Urgences non assignées"),
                overdue: _t("Relevés en retard"),
                deployed: _t("Équipements déployés"),
                unbilled: _t("Approuvé non facturé"),
                awaiting_report: _t("En attente de rapport"),
                jobs_suffix: _t("dossiers"),
                error_message: _t("Échec du chargement du tableau de bord. Veuillez réessayer."),
            },
            data: {
                unassigned_urgent_count: 0,
                reading_overdue_count: 0,
                deployed_equipment_count: 0,
                approved_unbilled_amount: 0,
                currency_code: "",
                approved_unbilled_job_count: 0,
                awaiting_report_count: 0,
            },
            amount_label: "",
            approved_jobs_label: "",
        });
        this._destroyed = false;
        onWillStart(async () => {
            await this._load();
        });
        this._timer = setInterval(() => this._load(), 60000);
        onWillUnmount(() => {
            this._destroyed = true;
            clearInterval(this._timer);
        });
    }

    async _load() {
        try {
            const data = await this.env.services.orm.call(
                "restoration.job", "get_dashboard_data", []
            );
            if (this._destroyed) {
                return;
            }
            this.state.data = {
                unassigned_urgent_count: data.unassigned_urgent_count || 0,
                reading_overdue_count: data.reading_overdue_count || 0,
                deployed_equipment_count: data.deployed_equipment_count || 0,
                approved_unbilled_amount: data.approved_unbilled_amount || 0,
                currency_code: data.currency_code || "",
                approved_unbilled_job_count: data.approved_unbilled_job_count || 0,
                awaiting_report_count: data.awaiting_report_count || 0,
            };
            this.state.amount_label = this._formatAmount(
                this.state.data.approved_unbilled_amount,
                this.state.data.currency_code
            );
            const jobCount = this.state.data.approved_unbilled_job_count;
            this.state.approved_jobs_label = `${jobCount} ${this.state.labels.jobs_suffix}`;
            this.state.error = "";
            this.state.loaded = true;
        } catch (e) {
            if (this._destroyed) {
                return;
            }
            this.state.error = this.state.labels.error_message;
            this.state.loaded = false;
        }
        if (!this._destroyed) {
            this.state.loading = false;
        }
    }

    _formatAmount(amount, currencyCode) {
        const value = typeof amount === "number" ? amount : parseFloat(amount) || 0;
        if (currencyCode) {
            try {
                return new Intl.NumberFormat("fr-FR", {
                    style: "currency",
                    currency: currencyCode,
                }).format(value);
            } catch (e) {
                // Fall through to the plain fallback below.
            }
        }
        return `${value} ${currencyCode || ""}`.trim();
    }

    _openList(resModel, domain) {
        this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            view_mode: "list,form",
            domain: domain,
            target: "current",
        });
    }

    async refresh() {
        await this._load();
    }

    openUnassignedUrgent() {
        this._openList("restoration.job", [["is_unassigned_urgent", "=", true]]);
    }

    openOverdueReadings() {
        this._openList("restoration.placement", [["reading_overdue", "=", true]]);
    }

    openDeployedEquipment() {
        this._openList("restoration.equipment", [["state", "=", "deployed"]]);
    }

    openApprovedUnbilled() {
        this._openList("restoration.job", [["amount_to_invoice", ">", 0]]);
    }

    openAwaitingReport() {
        this._openList("restoration.job", [["stage", "=", "report"]]);
    }
}
RestorationDashboard.template = "damage_restoration_manager.RestorationDashboard";

registry.category("actions").add("damage_restoration_dashboard", RestorationDashboard);
