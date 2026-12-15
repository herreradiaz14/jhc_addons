from odoo import api, fields, models


class SignatureType(models.Model):
    _name = "signature.type"
    _description = "Tipos de firma electrónica"
    _order = "sequence, id"

    name = fields.Char(string="Tipo de firma", compute="_compute_name", store=True)
    ttype = fields.Selection(
        [
            ("p12", "Archivo P12"),
            ("token", "Token"),
        ],
        string="Tipo",
        required=True,
    )
    sequence = fields.Integer(default=1)
    requires_device = fields.Boolean(string="Requiere dispositivo")
    device_cost = fields.Float(string="Costo dispositivo", digits=(10, 2), default=0.0)
    active = fields.Boolean(string="Activo", default=True)

    @api.depends("ttype")
    def _compute_name(self):
        labels = dict(self._fields["ttype"]._description_selection(self.env))
        for rec in self:
            rec.name = labels.get(rec.ttype, False)
