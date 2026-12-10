# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class WaterparkChecklistTemplate(models.Model):
    _name = "waterpark.checklist.template"
    _description = "Waterpark Checklist Template"
    _order = "code, id"
    _check_company_auto = True

    name = fields.Char(string="Name", required=True)
    code = fields.Char(string="Code", required=True, index=True)
    attraction_id = fields.Many2one(
        comodel_name="waterpark.attraction",
        string="Specific Attraction",
        ondelete="restrict",
        check_company=True,
    )
    attraction_type = fields.Selection(
        string="Attraction Type",
        selection=[
            ("slide", "Slide"),
            ("pool", "Pool"),
            ("children_pool", "Children Pool"),
            ("other", "Other"),
        ],
    )
    description = fields.Text(string="Description")
    is_active = fields.Boolean(
        string="Active", required=True, default=True
    )
    line_ids = fields.One2many(
        comodel_name="waterpark.checklist.template.line",
        inverse_name="checklist_template_id",
        string="Lines",
    )
    line_count = fields.Integer(
        string="Lines Count", compute="_compute_line_count"
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_checklist_template_code_company_uniq = models.Constraint(
        'UNIQUE(code, company_id)',
        'A checklist template with this code already exists in this company.',
    )

    @api.depends("line_ids")
    def _compute_line_count(self):
        for record in self:
            record.line_count = len(record.line_ids)

    def _check_code_unique_vals(self, vals_list, exclude_ids=()):
        seen = set()
        for vals in vals_list:
            code = vals.get("code")
            if not code:
                continue
            company_id = vals.get("company_id") or self.env.company.id
            key = (code, company_id)
            if key in seen:
                raise ValidationError(
                    _(
                        "A checklist template with code '%s' already exists in this company."
                    )
                    % code
                )
            seen.add(key)
        codes = [vals.get("code") for vals in vals_list if vals.get("code")]
        company_ids = [
            vals.get("company_id") or self.env.company.id for vals in vals_list
        ]
        if codes:
            domain = [("code", "in", codes), ("company_id", "in", company_ids)]
            if exclude_ids:
                domain.append(("id", "not in", list(exclude_ids)))
            existing = self.search(domain)
            for record in existing:
                if (record.code, record.company_id.id) in seen:
                    raise ValidationError(
                        _(
                            "A checklist template with code '%s' already exists in this company."
                        )
                        % record.code
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip().upper()
        self._check_code_unique_vals(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of a checklist template cannot be changed.")
                    )
        if vals.get("code"):
            vals = dict(vals)
            vals["code"] = vals["code"].strip().upper()
            for record in self:
                merged = {"code": vals["code"], "company_id": record.company_id.id}
                self._check_code_unique_vals([merged], exclude_ids=record.ids)
        return super().write(vals)

    @api.constrains("attraction_id", "attraction_type")
    def _check_attraction_type_coherence(self):
        for record in self:
            if record.attraction_id and record.attraction_type:
                if record.attraction_type != record.attraction_id.attraction_type:
                    raise ValidationError(
                        _(
                            "Template attraction type must match the specific attraction type."
                        )
                    )

class WaterparkChecklistTemplateLine(models.Model):
    _name = "waterpark.checklist.template.line"
    _description = "Waterpark Checklist Template Line"
    _order = "sequence, id"

    checklist_template_id = fields.Many2one(
        comodel_name="waterpark.checklist.template",
        string="Checklist Template",
        required=True,
        ondelete="cascade",
        index=True,
        check_company=True,
    )
    sequence = fields.Integer(
        string="Sequence", required=True, default=10
    )
    name = fields.Char(string="Item", required=True)
    instruction = fields.Text(string="Instruction")
    is_required = fields.Boolean(
        string="Required", required=True, default=True
    )
    is_blocking = fields.Boolean(
        string="Blocking", required=True, default=False
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=False,
        default=False,
        index=True,
        ondelete="cascade",
    )

    _waterpark_checklist_template_line_uniq = models.Constraint(
        'UNIQUE(checklist_template_id, sequence)',
        'Sequence already used in this checklist template.',
    )

    def _inherit_company_and_check(self, vals_list):
        seen = set()
        for vals in vals_list:
            template_id = vals.get("checklist_template_id")
            if template_id:
                template = self.env["waterpark.checklist.template"].browse(
                    template_id
                )
                if "company_id" not in vals or not vals.get("company_id"):
                    vals["company_id"] = template.company_id.id
                elif vals["company_id"] != template.company_id.id:
                    raise ValidationError(
                        _("Line company must match its checklist template company.")
                    )
                sequence = vals.get("sequence", 10)
                key = (template_id, sequence)
                if key in seen:
                    raise ValidationError(
                        _("Sequence already used in this checklist template.")
                    )
                seen.add(key)
        if seen:
            template_ids = list({item[0] for item in seen})
            sequences = list({item[1] for item in seen})
            existing = self.search(
                [
                    ("checklist_template_id", "in", template_ids),
                    ("sequence", "in", sequences),
                ]
            )
            for record in existing:
                key = (record.checklist_template_id.id, record.sequence)
                if key in seen:
                    raise ValidationError(
                        _("Sequence already used in this checklist template.")
                    )
        return vals_list

    @api.model_create_multi
    def create(self, vals_list):
        self._inherit_company_and_check(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if (
                    vals["company_id"]
                    and record.checklist_template_id
                    and vals["company_id"] != record.checklist_template_id.company_id.id
                ):
                    raise ValidationError(
                        _("Line company must match its checklist template company.")
                    )
        return super().write(vals)
