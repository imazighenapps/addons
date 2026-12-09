/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// Exhibition stand dashboard (specification section 18).
// ONE rpc call: exhibition.deployment.get_dashboard_data().
// All formatting (counts, card meta lines, damage/packing labels,
// state columns) is precomputed HERE; the XML template only shows.
export class ExhibitionDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            error: false,
            data: false,
            labels: {
                title: _t("Tableau de bord des stands"),
                refresh: _t("Actualiser"),
                loading: _t("Chargement du tableau de bord..."),
                error: _t("Les données du tableau de bord n'ont pas pu être chargées. Utilisez Actualiser pour réessayer."),
                generatedAt: _t("Généré le"),
                atWorkshop: _t("À l'atelier"),
                inTransit: _t("En transit"),
                atShow: _t("Sur salon"),
                returnedCheck: _t("En contrôle retour"),
                openDamages: _t("Avaries ouvertes"),
                mountingNext7: _t("Échéances de montage à 7 jours"),
                activeTitle: _t("Déploiements actifs par étape"),
                upcomingTitle: _t("Prochaines fenêtres de montage"),
                noneUpcoming: _t("Aucune fenêtre de montage à venir."),
                noneCard: _t("Aucun déploiement."),
                standsWord: _t("stand(s)"),
                deadlinesWord: _t("déploiement(s)"),
                damagesWord: _t("avarie(s) ouverte(s)"),
                packingComplete: _t("Colisage complet"),
                packingIncomplete: _t("Colisage incomplet"),
                noDamage: _t("Aucune avarie ouverte"),
                mountingWord: _t("Montage"),
                dismantlingWord: _t("Démontage"),
                standNumberWord: _t("Stand n°"),
                responsibleWord: _t("Responsable"),
            },
        });
        onWillStart(() => this.load());
        this._timer = setInterval(() => this.load(), 60000);
        onWillUnmount(() => clearInterval(this._timer));
    }

    async load() {
        try {
            const raw = await this.orm.call(
                "exhibition.deployment", "get_dashboard_data", []);
            this.state.data = this._prepare(raw || {});
            this.state.error = false;
        } catch (e) {
            this.state.data = false;
            this.state.error = true;
        }
        this.state.loading = false;
    }

    _countLabel(value) {
        return new Intl.NumberFormat(undefined).format(Number(value) || 0);
    }

    _shortDateTime(value) {
        // "YYYY-MM-DD HH:MM:SS" -> "YYYY-MM-DD HH:MM"
        const text = String(value || "");
        return text.length >= 16 ? text.slice(0, 16) : text;
    }

    _addDays(dateTime, days) {
        const parts = String(dateTime || "").slice(0, 10).split("-");
        const year = Number(parts[0]) || 0;
        const month = (Number(parts[1]) || 1) - 1;
        const day = Number(parts[2]) || 1;
        const date = new Date(Date.UTC(year, month, day));
        date.setUTCDate(date.getUTCDate() + days);
        const y = date.getUTCFullYear();
        const m = String(date.getUTCMonth() + 1).padStart(2, "0");
        const d = String(date.getUTCDate()).padStart(2, "0");
        return y + "-" + m + "-" + d + " 00:00:00";
    }

    _stateColumns(data) {
        const labels = this.state.labels;
        const order = [
            ["draft", _t("Brouillon")],
            ["packed", _t("Colisé")],
            ["in_transit_out", _t("En transit aller")],
            ["assembling", _t("Montage en cours")],
            ["assembled", _t("Monté")],
            ["live", _t("En service")],
            ["dismantling", _t("Démontage")],
            ["returned_check", _t("Contrôle retour")],
            ["closed", _t("Clos")],
        ];
        const byState = data.deployments_by_state || {};
        const active = data.active_deployments || [];
        return order.map(([key, label]) => ({
            key: key,
            label: label,
            count_label: this._countLabel(byState[key] || 0),
            cards: active
                .filter((d) => d.state === key)
                .map((d) => {
                    const damages = Number(d.open_damage_count) || 0;
                    return {
                        key: "dep-" + d.deployment_id,
                        deployment_id: d.deployment_id,
                        title: d.stand_name || "",
                        subtitle: d.show_name || "",
                        meta: [
                            labels.mountingWord + " : " + this._shortDateTime(d.mounting_start),
                            labels.dismantlingWord + " : " + this._shortDateTime(d.dismantling_start),
                        ].filter(Boolean).join(" - "),
                        has_open_damage: damages > 0,
                        damage_label: damages > 0
                            ? damages + " " + labels.damagesWord
                            : labels.noDamage,
                        packing_is_complete: !!d.packing_is_complete,
                        packing_label: d.packing_is_complete
                            ? labels.packingComplete
                            : labels.packingIncomplete,
                    };
                }),
        }));
    }

    _upcomingLines(data) {
        const labels = this.state.labels;
        return (data.upcoming_mounting_windows || []).map((w) => ({
            key: "win-" + w.deployment_id,
            deployment_id: w.deployment_id,
            title: [w.stand_name, w.show_name].filter(Boolean).join(" - "),
            meta: [
                w.stand_number ? labels.standNumberWord + " " + w.stand_number : "",
                labels.mountingWord + " : " + this._shortDateTime(w.mounting_start),
                w.responsible_name ? labels.responsibleWord + " : " + w.responsible_name : "",
            ].filter(Boolean).join(" - "),
        }));
    }

    _prepare(data) {
        const prepared = Object.assign({}, data);
        prepared.at_workshop_label = this._countLabel(data.stand_count_at_workshop);
        prepared.in_transit_label = this._countLabel(data.stand_count_in_transit);
        prepared.at_show_label = this._countLabel(data.stand_count_at_show);
        prepared.returned_check_label = this._countLabel(data.stand_count_in_returned_check);
        prepared.open_damage_label = this._countLabel(data.open_damage_count);
        prepared.mounting_7d_label = this._countLabel(data.mounting_deadlines_next_7_days);
        prepared.generated_at_label = this._shortDateTime(data.generated_at);
        prepared.state_columns = this._stateColumns(data);
        prepared.upcoming_lines = this._upcomingLines(data);
        return prepared;
    }

    _openList(resModel, domain, name) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            domain: domain || [],
            view_mode: "list,form",
            target: "current",
            name: name || resModel,
        });
    }

    _openRecord(resModel, resId, name) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            res_id: resId,
            view_mode: "form",
            target: "current",
            name: name || resModel,
        });
    }

    openAtWorkshop() {
        this._openList("exhibition.stand",
            [["stand_state", "=", "at_workshop"]], _t("Stands"));
    }

    openInTransit() {
        this._openList("exhibition.stand",
            [["stand_state", "=", "in_transit"]], _t("Stands"));
    }

    openAtShow() {
        this._openList("exhibition.stand",
            [["stand_state", "=", "at_show"]], _t("Stands"));
    }

    openReturnedCheck() {
        this._openList("exhibition.stand",
            [["stand_state", "=", "returned_check"]], _t("Stands"));
    }

    openOpenDamages() {
        this._openList("exhibition.deployment.damage.line",
            [["is_treated", "=", false]], _t("Avaries"));
    }

    openMountingNext7() {
        const data = this.state.data || {};
        const start = data.generated_at || "";
        const end = start ? this._addDays(start, 7) : "";
        this._openList("exhibition.deployment", [
            ["state", "in", ["draft", "packed", "in_transit_out", "assembling"]],
            ["mounting_start", ">=", start],
            ["mounting_start", "<=", end],
        ], _t("Déploiements"));
    }

    openDeployment(id) {
        this._openRecord("exhibition.deployment", id, _t("Déploiement"));
    }

    refresh() {
        this.load();
    }
}

ExhibitionDashboard.template = "exhibition_stand_manager.Dashboard";

registry.category("actions").add("exhibition_stand_manager.dashboard", ExhibitionDashboard);
