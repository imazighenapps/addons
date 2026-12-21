# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models


class DogDog(models.Model):
    _name = "dog.dog"
    _description = "Dog"
    _order = "name"

    name = fields.Char(required=True)
    breed = fields.Char()
    birth_date = fields.Date(string="Birth date")
    age_years = fields.Float(
        string="Age (years)", compute="_compute_age")
    sex = fields.Selection(
        [("male", "Male"), ("female", "Female")], default="male")
    neutered = fields.Boolean(string="Neutered/spayed")
    weight_kg = fields.Float(string="Weight (kg)")
    owner_id = fields.Many2one(
        "res.partner", string="Owner", required=True,
        domain="[('customer_rank', '>', 0)]")
    level = fields.Selection(
        [("puppy", "Puppy"), ("basic", "Basic"), ("intermediate", "Intermediate"),
         ("advanced", "Advanced"), ("reactivity", "Reactivity rehab")],
        default="puppy", required=True, string="Current level")
    vaccination_expiry = fields.Date(
        string="Vaccination expiry",
        help="Next vaccination due date (core vaccines / rabies).")
    vaccination_reminder_for = fields.Date(
        string="Vaccination reminder sent for",
        readonly=True, copy=False)
    vet_name = fields.Char(string="Veterinarian")
    vet_phone = fields.Char(string="Vet phone")
    reactivity_level = fields.Selection(
        [("none", "None"), ("mild", "Mild"), ("moderate", "Moderate"),
         ("high", "High")],
        default="none", string="Reactivity")
    muzzle_required = fields.Boolean(string="Muzzle required")
    behavior_notes = fields.Text(
        string="Behavior notes",
        help="Triggers, fears, aggression history, what works...")
    medical_notes = fields.Text(string="Medical notes")
    photo_ids = fields.Many2many(
        "ir.attachment", string="Photos",
        relation="dog_photo_rel", column1="dog_id", column2="attachment_id")
    registration_ids = fields.One2many(
        "dog.registration", "dog_id", string="Registrations")
    stay_ids = fields.One2many(
        "dog.stay", "dog_id", string="Board & train stays")
    assessment_ids = fields.One2many(
        "dog.assessment", "dog_id", string="Skill assessments")
    mastered_count = fields.Integer(
        compute="_compute_mastered", store=True, string="Skills mastered")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    @api.depends("birth_date")
    def _compute_age(self):
        today = fields.Date.context_today(self)
        for dog in self:
            if dog.birth_date:
                dog.age_years = (today - dog.birth_date).days / 365.0
            else:
                dog.age_years = 0.0

    @api.depends("assessment_ids.skill_id", "assessment_ids.result",
                 "assessment_ids.date")
    def _compute_mastered(self):
        for dog in self:
            latest = {}
            for assessment in dog.assessment_ids.sorted(
                    key=lambda a: (a.date or fields.Date.context_today(dog), a.id)):
                latest[assessment.skill_id.id] = assessment.result
            dog.mastered_count = sum(
                1 for result in latest.values() if result == "mastered")

    def action_open_registrations(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Registrations"),
            "res_model": "dog.registration",
            "view_mode": "list,form",
            "domain": [("dog_id", "=", self.id)],
            "context": {"default_dog_id": self.id},
        }

    @api.model
    def cron_vaccination_reminders(self):
        today = fields.Date.context_today(self)
        horizon = today + timedelta(days=30)
        dogs = self.search([
            ("vaccination_expiry", "!=", False),
            ("vaccination_expiry", ">=", today),
            ("vaccination_expiry", "<=", horizon),
        ])
        for dog in dogs:
            if dog.vaccination_reminder_for == dog.vaccination_expiry:
                continue
            partner = dog.owner_id
            if partner and partner.email:
                self.env["mail.mail"].create({
                    "subject": _("Vaccination due soon for %s") % dog.name,
                    "body_html": _(
                        "<p>Hello,</p><p>The vaccinations of <b>%(dog)s</b> "
                        "are due on <b>%(date)s</b>. Please book an "
                        "appointment with your veterinarian.</p>",
                        dog=dog.name, date=dog.vaccination_expiry),
                    "email_to": partner.email,
                    "model": "dog.dog",
                    "res_id": dog.id,
                }).send()
            dog.vaccination_reminder_for = dog.vaccination_expiry
        return True


class DogSkill(models.Model):
    _name = "dog.skill"
    _description = "Course Skill"
    _order = "course_id, sequence, name"

    course_id = fields.Many2one(
        "dog.course", required=True, ondelete="cascade")
    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    description = fields.Text(translate=True)


class DogAssessment(models.Model):
    _name = "dog.assessment"
    _description = "Skill Assessment"
    _order = "dog_id, date desc, id desc"

    dog_id = fields.Many2one(
        "dog.dog", required=True, ondelete="cascade")
    skill_id = fields.Many2one(
        "dog.skill", required=True, string="Skill")
    course_id = fields.Many2one(
        related="skill_id.course_id", store=True, readonly=True)
    session_id = fields.Many2one(
        "dog.session", string="Assessed in session")
    trainer_id = fields.Many2one(
        "res.users", string="Trainer",
        default=lambda self: self.env.user)
    date = fields.Date(
        required=True, default=fields.Date.context_today)
    result = fields.Selection(
        [("not_started", "Not started"), ("learning", "Learning"),
         ("mastered", "Mastered"), ("problem", "Problem")],
        default="learning", required=True)
    notes = fields.Text()
