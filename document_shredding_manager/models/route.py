# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ShredRoute(models.Model):
    _name = "shred.route"
    _description = "Collection Route"
    _order = "date desc, id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Route Ref", default=lambda self: _("New"),
        copy=False, readonly=True, index=True)
    date = fields.Date(
        string="Date", required=True,
        default=lambda self: fields.Date.context_today(self), tracking=True)
    driver_id = fields.Many2one(
        "res.users", string="Driver", ondelete="set null",
        domain="[('share', '=', False)]", check_company=True)
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Done")],
        string="State", default="draft", required=True,
        copy=False, tracking=True, index=True)
    collection_ids = fields.One2many(
        "shred.collection", "route_id", string="Collections")
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("shred.route")
                    or _("New"))
        return super().create(vals_list)

    def action_done(self):
        for route in self:
            if route.state != "draft":
                raise UserError(_("Only a draft route can be completed."))
            route.state = "done"
        return True
