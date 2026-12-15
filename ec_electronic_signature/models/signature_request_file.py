from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

FILE_TYPES = [
    ("id_card_front", "Cédula anverso"),
    ("id_card_back", "Cédula reverso"),
    ("selfie_photo", "Foto tipo selfie"),
    ("ruc_document", "Copia RUC actualizado"),
    ("appointment_document", "Nombramiento actualizado"),
    ("other", "Otro"),
]


class SignatureRequestFile(models.Model):
    _name = "signature.request.file"
    _description = "Archivos para solicitud de firma electrónica"
    _order = "request_id, file_type, id"

    request_id = fields.Many2one(
        "signature.request",
        string="Solicitud",
        required=True,
        ondelete="cascade",
        index=True,
    )
    file_type = fields.Selection(
        FILE_TYPES,
        string="Tipo de archivo",
        required=True,
    )
    file = fields.Binary(string="Archivo", attachment=True, required=True)
    filename = fields.Char(string="Nombre del archivo")
    notes = fields.Char(string="Observaciones")

    _request_file_type_unique = models.UniqueIndex(
        "(request_id, file_type) WHERE file_type != 'other'",
        "Solo se permite un archivo por cada tipo en la misma solicitud.",
    )

    @api.depends("file_type", "filename")
    def _compute_display_name(self):
        labels = dict(self._fields["file_type"]._description_selection(self.env))
        for rec in self:
            label = labels.get(rec.file_type, "")
            rec.display_name = f"{label} - {rec.filename}" if rec.filename else label

    @api.constrains("filename")
    def _check_file_extension(self):
        allowed_ext = (".pdf", ".jpg", ".jpeg", ".png")
        for rec in self:
            if rec.filename and not rec.filename.lower().endswith(allowed_ext):
                raise ValidationError(
                    _(
                        'El archivo "%s" no tiene un formato permitido. Use PDF, JPG, JPEG o PNG.'
                    )
                    % rec.filename
                )

    def write(self, vals):
        requests = self.request_id
        res = super().write(vals)
        if {
            "file",
            "file_type",
            "request_id",
        } & vals.keys() and not self.env.context.get("signature_request_writing"):
            (requests | self.request_id)._check_required_documents_and_fields()
        return res

    def unlink(self):
        requests = self.request_id
        res = super().unlink()
        if not self.env.context.get("signature_request_writing"):
            requests.exists()._check_required_documents_and_fields()
        return res
