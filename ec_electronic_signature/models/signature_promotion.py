from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SignaturePromotion(models.Model):
    _name = "signature.promotion"
    _description = "Promociones de firma electrónica"
    _order = "date_start desc, id desc"

    name = fields.Char(string="Nombre de la promoción", required=True)
    code = fields.Char(string="Código promo")
    date_start = fields.Date(string="Fecha inicio", required=True)
    date_end = fields.Date(string="Fecha fin", required=True)
    signature_type_id = fields.Many2one(
        "signature.type",
        string="Aplica a tipo",
        help="Dejar vacío si aplica a todos los tipos.",
    )
    validity_id = fields.Many2one(
        "signature.validity",
        string="Aplica a vigencia",
        help="Dejar vacío si aplica a todas las vigencias.",
    )
    discount_type = fields.Selection(
        [
            ("fixed_price", "Precio final fijo"),
            ("percentage", "Porcentaje de descuento (%)"),
            ("fixed_discount", "Descuento fijo ($)"),
        ],
        string="Tipo de promoción",
        required=True,
        default="fixed_price",
    )
    promo_value = fields.Float(
        string="Valor / Porcentaje", digits=(10, 2), required=True
    )
    override_cost_to_pay = fields.Float(
        string="Costo base especial (Opcional)",
        digits=(10, 2),
        help="Si es mayor a 0, reemplaza el valor a pagar al proveedor durante la promoción.",
    )
    active = fields.Boolean(string="Activo", default=True)

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for rec in self:
            if rec.date_start and rec.date_end and rec.date_end < rec.date_start:
                raise ValidationError(
                    _(
                        "La fecha fin de la promoción no puede ser menor a la fecha inicio."
                    )
                )
