/** @odoo-module **/
import { Component, useState, onWillStart } from "@odoo/owl";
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

function textOrDash(value) {
    return value ? String(value) : "-";
}

export class FtthDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: false,
            labels: {
                title: _t("Tableau de bord FTTH"),
                refresh: _t("Actualiser"),
                loading: _t("Chargement du tableau de bord..."),
                load_failed: _t("Échec du chargement. Utilisez Actualiser pour réessayer."),
                generated_at: _t("Généré le"),
                pending_validation: _t("À valider"),
                pending_amount: _t("Montant en attente de validation"),
                first_visit_rate: _t("Réussite 1re visite"),
                first_visit_detail: _t("succès sur"),
                overdue: _t("En retard"),
                invoiced_month: _t("Facturé ce mois"),
                total_orders: _t("Ordres suivis"),
                by_state: _t("Ordres par état"),
                orders: _t("ordres"),
                by_failure_reason: _t("Échecs du mois par motif"),
                failure_reason: _t("Motif"),
                code: _t("Code"),
                imputability: _t("Imputabilité"),
                count: _t("Nombre"),
                no_failure: _t("Aucun échec ce mois-ci."),
                by_technician: _t("Charge par technicien"),
                technician: _t("Technicien"),
                assigned: _t("Assignées"),
                completed: _t("Terminées"),
                failed: _t("Échecs"),
                validated: _t("Validées"),
                no_technician: _t("Aucun ordre ce mois-ci."),
                overdue_orders: _t("Ordres en retard"),
                no_overdue: _t("Aucun ordre en retard."),
                reference: _t("Référence opérateur"),
                order_name: _t("Ordre"),
                scheduled_date: _t("Date planifiée"),
                user_name: _t("Technicien"),
                unassigned: _t("Non assigné"),
                no_reason: _t("Sans motif"),
            },
        });
        onWillStart(() => this.load());
    }

    async load() {
        try {
            const data = await this.orm.call(
                "ftth.work.order", "get_dashboard_data", []
            );
            if (data.generated_at) {
                data.generated_at = String(data.generated_at)
                    .replace("T", " ").slice(0, 19);
            }
            const kpi = data.kpi || {};
            const byState = data.by_state || [];
            let total = 0;
            byState.forEach((item) => {
                total += typeof item.count === "number" ? item.count : 0;
            });
            data.total_orders = total;
            data.by_state = byState.map((item) => {
                const share = total > 0 ? (item.count * 100) / total : 0;
                return {
                    ...item,
                    count_label: fmt(item.count, 0),
                    share_label: fmt(share, 0),
                    share_bar: share > 100 ? 100 : share,
                };
            });
            data.by_failure_reason = (data.by_failure_reason || []).map((item) => ({
                ...item,
                reason_key: item.failure_reason_id ? item.failure_reason_id : 0,
                code_label: textOrDash(item.code),
                label_label: item.label ? String(item.label) : this.state.labels.no_reason,
                imputability_label: textOrDash(item.imputability),
                count_label: fmt(item.count, 0),
            }));
            data.by_technician = (data.by_technician || []).map((item) => ({
                ...item,
                tech_key: item.user_id ? item.user_id : 0,
                name_label: item.name ? String(item.name) : this.state.labels.unassigned,
                assigned_label: fmt(item.assigned_count, 0),
                completed_label: fmt(item.completed_count, 0),
                failed_label: fmt(item.failed_count, 0),
                validated_label: fmt(item.validated_count, 0),
            }));
            data.overdue_orders = (data.overdue_orders || []).map((item) => ({
                ...item,
                scheduled_label: textOrDash(item.scheduled_date),
                user_label: item.user_name ? String(item.user_name) : this.state.labels.unassigned,
            }));
            data.kpi = {
                ...kpi,
                pending_validation_count: kpi.pending_validation_count || 0,
                first_visit_numerator: kpi.first_visit_numerator || 0,
                first_visit_denominator: kpi.first_visit_denominator || 0,
                overdue_count: kpi.overdue_count || 0,
                first_visit_success_rate: kpi.first_visit_success_rate || 0,
                pending_amount_label: fmt(kpi.pending_validation_amount, 2),
                invoiced_label: fmt(kpi.invoiced_amount_month, 2),
                rate_label: fmt(kpi.first_visit_success_rate, 1),
            };
            this.state.data = data;
        } catch (e) {
            this.state.data = false;
        }
        this.state.loading = false;
    }

    openWorkOrder(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "ftth.work.order",
            res_id: id,
            view_mode: "form",
            target: "current",
        });
    }
}
FtthDashboard.template = "ftth_install_manager.FtthDashboard";

registry.category("actions").add("ftth_install_manager.dashboard", FtthDashboard);
