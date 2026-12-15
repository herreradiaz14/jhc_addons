from odoo import api, fields, models


class SignatureTariff(models.Model):
    _name = "signature.tariff"
    _description = "Tarifas de firma electrónica"
    _order = "signature_type_id, is_renewal, validity_id"

    name = fields.Char(string="Descripción", compute="_compute_name", store=True)
    signature_type_id = fields.Many2one(
        "signature.type", string="Tipo de firma", required=True, ondelete="restrict"
    )
    validity_id = fields.Many2one(
        "signature.validity", string="Vigencia", required=True, ondelete="restrict"
    )
    is_renewal = fields.Boolean(string="Es renovación", default=False)
    is_available = fields.Boolean(
        string="Disponible para emisión",
        default=True,
        help="Desmarcar para vigencias que no se emiten.",
    )
    cost_to_pay = fields.Float(string="A Pagar", digits=(10, 2), required=True)
    suggested_price = fields.Float(
        string="P.V.P.",
        digits=(10, 2),
        required=True,
        help="Precio al público sugerido",
    )
    active = fields.Boolean(string="Activo", default=True)

    _tariff_unique_combo = models.Constraint(
        "UNIQUE(signature_type_id, validity_id, is_renewal)",
        "Ya existe una tarifa configurada para esta combinación de tipo, vigencia y renovación.",
    )

    @api.depends("signature_type_id", "validity_id", "is_renewal")
    def _compute_name(self):
        for rec in self:
            tipo = rec.signature_type_id.name or ""
            vig = rec.validity_id.name or ""
            ren = " (Renovación)" if rec.is_renewal else ""
            rec.name = f"{tipo} - {vig}{ren}"
