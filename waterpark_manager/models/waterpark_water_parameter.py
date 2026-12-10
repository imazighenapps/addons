# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class WaterparkWaterParameter(models.Model):
    _name = "waterpark.water.parameter"
    _description = "Waterpark Water Parameter"
    _order = "sequence, code, id"
    _check_company_auto = True

    name = fields.Char(string="Name", required=True)
    code = fields.Char(string="Code", required=True, index=True)
    unit = fields.Char(string="Unit", required=True)
    min_value = fields.Float(string="Min Value", digits=(16, 3))
    max_value = fields.Float(string="Max Value", digits=(16, 3))
    sequence = fields.Integer(string="Sequence", required=True, default=10)
    is_active = fields.Boolean(
        string="Active", required=True, default=True
    )
    description = fields.Text(string="Description")
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_water_parameter_code_company_uniq = models.Constraint(
        'UNIQUE(code, company_id)',
        'A water parameter with this code already exists in this company.',
    )
    _waterpark_water_parameter_min_max_check = models.Constraint(
        'CHECK(min_value IS NULL OR max_value IS NULL OR min_value <= max_value)',
        'Min value must be less than or equal to max value.',
    )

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
                        "A water parameter with code '%s' already exists in this company."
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
                            "A water parameter with code '%s' already exists in this company."
                        )
                        % record.code
                    )

    @staticmethod
    def _check_min_max_values(min_value, max_value):
        # Pre-create guard (spec 5): raise ValidationError before the
        # SQL CHECK can fire an IntegrityError on INSERT. Empty Float
        # values read as 0.0 in Odoo 18, hence the falsiness test.
        if min_value and max_value and min_value > max_value:
            raise ValidationError(
                _("Min value must be less than or equal to max value.")
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip().upper()
            self._check_min_max_values(
                vals.get("min_value"), vals.get("max_value")
            )
        self._check_code_unique_vals(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of a water parameter cannot be changed.")
                    )
        if "min_value" in vals or "max_value" in vals:
            for record in self:
                self._check_min_max_values(
                    vals.get("min_value", record.min_value),
                    vals.get("max_value", record.max_value),
                )
        if vals.get("code"):
            vals = dict(vals)
            vals["code"] = vals["code"].strip().upper()
            for record in self:
                merged = {"code": vals["code"], "company_id": record.company_id.id}
                self._check_code_unique_vals([merged], exclude_ids=record.ids)
        return super().write(vals)

    @api.constrains("min_value", "max_value")
    def _check_min_max(self):
        for record in self:
            # Empty Float reads as 0.0 in Odoo 18, not False.
            self._check_min_max_values(record.min_value, record.max_value)
