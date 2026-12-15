from odoo import fields, models


class SignatureValidity(models.Model):
    _name = "signature.validity"
    _description = "Vigencia de firma electrónica"
    _order = "sequence, id"

    name = fields.Char(string="Nombre", required=True)
    sequence = fields.Integer(string="Secuencia", default=1)
    duration_value = fields.Integer(string="Duración", required=True, default=1)
    duration_unit = fields.Selection(
        [
            ("days", "Días"),
            ("months", "Meses"),
            ("years", "Años"),
        ],
        string="Unidad de tiempo",
        required=True,
        default="years",
    )
    active = fields.Boolean(string="Activo", default=True)
