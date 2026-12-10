/** @odoo-module **/
import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

// Ordre fixe des motifs de fermeture (spec §7.7 / §7.8), libellés FR.
const CLOSURE_REASON_ITEMS = [
    ["weather", "Météo"],
    ["maintenance", "Maintenance"],
    ["incident", "Incident"],
    ["staffing", "Personnel"],
    ["water_quality", "Qualité de l'eau"],
    ["other", "Autre"],
];

function toCount(value) {
    const count = Number(value);
    return Number.isFinite(count) ? count : 0;
}

function toNameList(values) {
    if (!Array.isArray(values)) {
        return [];
    }
    return values
        .map((value) => String(value))
        .filter((name) => name.length > 0);
}

function toNamedItems(values, prefix) {
    return toNameList(values).map((name, index) => ({
        key: `${prefix}-${index}-${name}`,
        name,
    }));
}

function errorMessage(error) {
    if (error && error.data && error.data.message) {
        return String(error.data.message);
    }
    if (error && error.message) {
        return String(error.message);
    }
    return "Impossible de charger le tableau de bord du parc.";
}

// Construit le modèle d'affichage complet à partir du payload §7.8.
// Toutes les valeurs dérivées (libellés, clés, booléens d'affichage) sont
// préparées ici pour que le template reste sans logique.
function buildDashboardData(raw) {
    const source = raw && typeof raw === "object" ? raw : {};
    const week = source.week && typeof source.week === "object" ? source.week : {};
    const counts =
        source.closure_reason_counts && typeof source.closure_reason_counts === "object"
            ? source.closure_reason_counts
            : {};
    const details = Array.isArray(source.water_retests_pending_details)
        ? source.water_retests_pending_details
        : [];
    const retestDetails = details.map((item, index) => {
        const safe = item && typeof item === "object" ? item : {};
        const attractionName = safe.attraction_name ? String(safe.attraction_name) : "";
        const parameterName = safe.parameter_name ? String(safe.parameter_name) : "";
        const testId = toCount(safe.test_id);
        return {
            key: `${attractionName}-${parameterName}-${testId}-${index}`,
            attractionName,
            parameterName,
            testId,
            hasTestId: testId > 0,
            testLabel: testId > 0 ? `Test n° ${testId}` : "",
        };
    });
    const weekBasins = toNamedItems(week.basins_without_water_test_7d, "basin");
    const recentBlocked = toNamedItems(source.recent_blocked_attraction_names, "blocked");
    return {
        date: source.date ? String(source.date) : "",
        attractionsTotal: toCount(source.attractions_total),
        attractionsOpenToday: toCount(source.attractions_open_today),
        attractionsClosedToday: toCount(source.attractions_closed_today),
        attractionsBlockedToday: toCount(source.attractions_blocked_today),
        attractionsWithoutChecklistToday: toCount(source.attractions_without_checklist_today),
        checklistsTotalToday: toCount(source.checklists_total_today),
        checklistsCompletedToday: toCount(source.checklists_completed_today),
        checklistsIncompleteToday: toCount(source.checklists_incomplete_today),
        checklistsConformingToday: toCount(source.checklists_conforming_today),
        waterTestsToday: toCount(source.water_tests_today),
        waterTestsOutOfRangeToday: toCount(source.water_tests_out_of_range_today),
        waterRetestsPending: toCount(source.water_retests_pending),
        retestDetails,
        hasRetests: retestDetails.length > 0,
        hasNoRetests: retestDetails.length === 0,
        incidentsOpen: toCount(source.incidents_open),
        incidentsCriticalOpen: toCount(source.incidents_critical_open),
        incidentsToday: toCount(source.incidents_today),
        maintenancesDue: toCount(source.maintenances_due),
        maintenancesOverdue: toCount(source.maintenances_overdue),
        closureReasons: CLOSURE_REASON_ITEMS.map(([key, label]) => ({
            key,
            label,
            count: toCount(counts[key]),
        })),
        weekChecklistsBlocked: toCount(week.checklists_blocked),
        weekChecklistsIncomplete: toCount(week.checklists_incomplete),
        weekWaterTestsOutOfRange: toCount(week.water_tests_out_of_range),
        weekWaterRetestsPending: toCount(week.water_retests_pending),
        weekIncidentsOpened: toCount(week.incidents_opened),
        weekIncidentsCriticalOpened: toCount(week.incidents_critical_opened),
        weekBasinsWithoutWaterTest: weekBasins,
        hasBasinsWithoutWaterTest: weekBasins.length > 0,
        hasNoBasinsWithoutWaterTest: weekBasins.length === 0,
        recentBlockedAttractions: recentBlocked,
        hasRecentBlockedAttractions: recentBlocked.length > 0,
        hasNoRecentBlockedAttractions: recentBlocked.length === 0,
    };
}

function emptyDashboardData() {
    return buildDashboardData({});
}

export class WaterparkDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            loading: true,
            hasError: false,
            error: "",
            isReady: false,
            data: emptyDashboardData(),
        });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        this.state.hasError = false;
        this.state.error = "";
        this.state.isReady = false;
        try {
            const raw = await this.orm.call("waterpark.attraction", "get_dashboard_data", []);
            this.state.data = buildDashboardData(raw || {});
            this.state.isReady = true;
        } catch (error) {
            this.state.data = emptyDashboardData();
            this.state.error = errorMessage(error);
            this.state.hasError = true;
        } finally {
            this.state.loading = false;
        }
    }
}

WaterparkDashboard.template = "waterpark_manager.WaterparkDashboard";

registry.category("actions").add("waterpark_dashboard", WaterparkDashboard);
