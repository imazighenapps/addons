/** @odoo-module **/
import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class OcrValidation extends Component {
    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({
            loading: true,
            busy: false,
            captures: [],
            currentId: false,
            data: false,
            docUrl: "",
            isImage: false,
            lines: [],
            labels: {
                title: _t("Invoice validation"),
                select: _t("Capture to review"),
                refresh: _t("Refresh"),
                save: _t("Save corrections"),
                match: _t("Match supplier"),
                bill: _t("Create vendor bill"),
                reject: _t("Reject"),
                extract: _t("Re-run extraction"),
                open: _t("Open document"),
                none: _t("No capture waiting for validation."),
                docmissing: _t("No document attached to this capture."),
                supplier: _t("Supplier"),
                vat: _t("VAT"),
                number: _t("Invoice number"),
                date: _t("Invoice date"),
                due: _t("Due date"),
                untaxed: _t("Untaxed"),
                tax: _t("Tax"),
                total: _t("Total"),
                currency: _t("Currency"),
                partner: _t("Matched supplier"),
                lines: _t("Extracted lines"),
                description: _t("Description"),
                qty: _t("Qty"),
                price: _t("Unit price"),
                addline: _t("Add line"),
                billdone: _t("Vendor bill"),
            },
        });
        onWillStart(() => this.loadCaptures(true));
    }

    get current() {
        return this.state.data;
    }

    async loadCaptures(autoSelect = false) {
        try {
            const captures = await this.orm.call(
                "invoice.ocr.capture", "get_pending_captures", []);
            this.state.captures = captures;
            if (autoSelect || !this.state.currentId) {
                const first = captures.length ? captures[0].id : false;
                if (first) {
                    await this.selectCapture(first);
                } else {
                    this.state.data = false;
                    this.state.loading = false;
                }
            }
        } catch (error) {
            this.notify("danger", error.message || String(error));
            this.state.loading = false;
        }
    }

    async selectCapture(captureId) {
        this.state.currentId = captureId;
        this.state.loading = true;
        try {
            const data = await this.orm.call(
                "invoice.ocr.capture", "get_validation_data", [captureId]);
            this.state.data = data || false;
            this.state.lines = data ? data.lines.map((line) => ({ ...line })) : [];
            this.state.isImage = Boolean(
                data && data.attachment
                && (data.attachment.mimetype || "").startsWith("image/"));
            this.state.docUrl = data && data.attachment
                ? `/web/content/ir.attachment/${data.attachment.id}/datas?download=false`
                : "";
        } catch (error) {
            this.notify("danger", error.message || String(error));
        }
        this.state.loading = false;
    }

    onCaptureChange(ev) {
        const value = parseInt(ev.target.value || "0", 10);
        if (value) {
            this.selectCapture(value);
        }
    }

    onField(ev) {
        const field = ev.target.dataset.field;
        if (field) {
            this.state.data[field] = ev.target.value;
        }
    }

    onLine(field, index, ev) {
        this.state.lines[index][field] = ev.target.value;
    }

    addLine() {
        this.state.lines.push({ id: false, description: "", quantity: 1, price_unit: 0 });
    }

    removeLine(index) {
        this.state.lines.splice(index, 1);
    }

    async save() {
        if (!this.state.data) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call("invoice.ocr.capture", "save_validation", [
                this.state.data.id,
                {
                    supplier_name: this.state.data.supplier_name,
                    supplier_vat: this.state.data.supplier_vat,
                    invoice_number: this.state.data.invoice_number,
                    invoice_date: this.state.data.invoice_date || false,
                    due_date: this.state.data.due_date || false,
                    amount_untaxed: this.state.data.amount_untaxed,
                    amount_tax: this.state.data.amount_tax,
                    amount_total: this.state.data.amount_total,
                    currency: this.state.data.currency,
                },
                this.state.lines.map((line) => ({
                    description: line.description,
                    quantity: line.quantity,
                    price_unit: line.price_unit,
                })),
            ]);
            this.notify("success", _t("Corrections saved."));
            await this.selectCapture(this.state.data.id);
        } catch (error) {
            this.notify("danger", error.message || String(error));
        }
        this.state.busy = false;
    }

    async matchPartner() {
        if (!this.state.data) {
            return;
        }
        this.state.busy = true;
        try {
            await this.save();
            await this.orm.call(
                "invoice.ocr.capture", "action_match_partner", [[this.state.data.id]]);
            this.notify("success", _t("Supplier matched."));
            await this.selectCapture(this.state.data.id);
        } catch (error) {
            this.notify("danger", error.message || String(error));
        }
        this.state.busy = false;
    }

    async createBill() {
        if (!this.state.data) {
            return;
        }
        this.state.busy = true;
        try {
            await this.save();
            await this.orm.call(
                "invoice.ocr.capture", "action_create_bill", [[this.state.data.id]]);
            this.notify("success", _t("Draft vendor bill created."));
            await this.loadCaptures();
        } catch (error) {
            this.notify("danger", error.message || String(error));
        }
        this.state.busy = false;
    }

    async reject() {
        if (!this.state.data) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(
                "invoice.ocr.capture", "action_reject", [[this.state.data.id]]);
            this.notify("warning", _t("Capture rejected."));
            await this.loadCaptures();
        } catch (error) {
            this.notify("danger", error.message || String(error));
        }
        this.state.busy = false;
    }

    async extract() {
        if (!this.state.data) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(
                "invoice.ocr.capture", "action_extract", [[this.state.data.id]]);
            await this.selectCapture(this.state.data.id);
            this.notify("success", _t("Extraction finished."));
        } catch (error) {
            this.notify("danger", error.message || String(error));
        }
        this.state.busy = false;
    }

    openBill() {
        if (!this.state.data || !this.state.data.bill_id) {
            return;
        }
        this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: this.state.data.bill_id,
            view_mode: "form",
            target: "current",
        });
    }

    notify(type, message) {
        this.notification.add(message, { type });
    }
}
OcrValidation.template = "invoice_ocr_capture.Validation";

registry.category("actions").add("invoice_ocr_validation", OcrValidation);
