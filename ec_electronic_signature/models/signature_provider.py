from odoo import fields, models


class SignatureProvider(models.Model):
    _name = "signature.provider"
    _description = "Proveedor de firma electrónica"
    _order = "code"

    name = fields.Char(string="Nombre del proveedor", required=True)
    code = fields.Char(string="Código", required=True, size=10)
    active = fields.Boolean(string="Activo", default=True)

    _code_uniq = models.Constraint(
        "UNIQUE(code)",
        "El código del proveedor debe ser único.",
    )
