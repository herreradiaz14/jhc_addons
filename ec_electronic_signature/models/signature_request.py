from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SignatureRequest(models.Model):
    _name = "signature.request"
    _description = "Solicitud de firma electrónica"
    _inherit = ["portal.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "request_date desc, id desc"

    name = fields.Char(
        string="No. Solicitud",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("Nuevo"),
    )
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("pending_payment", "Pendiente de pago"),
            ("in_process", "En emisión"),
            ("issued", "Emitida"),
            ("expired", "Caducada"),
            ("cancelled", "Cancelada"),
        ],
        string="Estado",
        default="draft",
        tracking=True,
        required=True,
    )

    origin_channel = fields.Selection(
        [
            ("backend", "Panel administrativo"),
            ("portal", "Portal cliente"),
        ],
        string="Canal de registro",
        default="backend",
        readonly=True,
    )

    user_id = fields.Many2one(
        "res.users",
        string="Ingresado por",
        default=lambda self: self.env.user,
        tracking=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Cliente",
        help="Vincula o crea automáticamente el cliente en contactos.",
    )
    certifying_company = fields.Selection(
        [
            ("lazzate", "LAZZATE CIA. LTDA."),
            ("uanataca", "UANATACA ECUADOR S.A."),
            ("security", "SECURITY DATA"),
        ],
        string="Empresa certificadora",
        required=True,
        default="lazzate",
        tracking=True,
    )

    # --- TIPO DE SOLICITANTE ---
    person_type = fields.Selection(
        [
            ("natural", "Persona natural"),
            ("legal_entity", "Persona jurídica"),
            ("company_member", "Miembro de empresa"),
        ],
        string="Tipo de persona",
        required=True,
        default="natural",
        tracking=True,
    )

    # --- DATOS PERSONA NATURAL (y datos base del solicitante/rep. legal) ---
    identification_number = fields.Char(string="Cédula", size=10, tracking=True)
    first_name = fields.Char(string="Nombres")
    last_name = fields.Char(string="Apellidos")
    full_name = fields.Char(
        string="Nombres completos / Razón social",
        compute="_compute_full_name",
        store=True,
    )
    address_city = fields.Char(string="Dirección / Ciudad")
    fingerprint_code = fields.Char(
        string="Código dactilar", size=15, help="Ubicado en el reverso de la cédula"
    )
    has_ruc = fields.Selection(
        [
            ("no", "NO"),
            ("yes", "SÍ"),
        ],
        string="¿Tiene RUC?",
        default="no",
    )
    ruc_number = fields.Char(string="Número de RUC", size=13)
    email = fields.Char(string="Correo electrónico", required=True)
    mobile = fields.Char(string="Número de celular", required=True)

    # --- DATOS ADICIONALES PERSONA JURÍDICA ---
    company_name = fields.Char(string="Razón social de la empresa")

    # --- ADJUNTOS REQUERIDOS ---
    file_ids = fields.One2many(
        "signature.request.file",
        "request_id",
        string="Archivos adjuntos",
        copy=False,
    )

    # --- CONFIGURACIÓN DE LA FIRMA Y FECHAS ---
    request_date = fields.Date(
        string="Fecha de solicitud",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    issue_date = fields.Date(string="Fecha de emisión", tracking=True)
    expiration_date = fields.Date(
        string="Fecha de caducidad",
        compute="_compute_expiration_date",
        store=True,
        tracking=True,
    )
    expiration_notified = fields.Boolean(
        string="Notificación de caducidad enviada", default=False, copy=False
    )

    signature_type_id = fields.Many2one(
        "signature.type", string="Tipo de firma", required=True, tracking=True
    )
    validity_id = fields.Many2one(
        "signature.validity", string="Vigencia", required=True, tracking=True
    )
    is_renewal = fields.Boolean(string="¿Es renovación?", default=False, tracking=True)
    include_device = fields.Boolean(string="Incluir costo dispositivo", default=False)

    # --- PRECIOS, PROMOCIONES Y GANANCIA ---
    tariff_id = fields.Many2one(
        "signature.tariff",
        string="Tarifa aplicada",
        compute="_compute_tariff_id",
        store=True,
    )
    promotion_id = fields.Many2one(
        "signature.promotion",
        string="Promoción",
        domain="[('date_start', '<=', request_date), ('date_end', '>=', request_date),"
        " '|', ('signature_type_id', '=', False), ('signature_type_id', '=', signature_type_id),"
        " '|', ('validity_id', '=', False), ('validity_id', '=', validity_id)]",
    )
    is_manual_price = fields.Boolean(string="Editar valores manualmente", default=False)
    total_amount = fields.Float(string="Total (Cobrado)", digits=(10, 2), tracking=True)
    amount_to_pay = fields.Float(
        string="A pagar (Costo proveedor)", digits=(10, 2), tracking=True
    )
    profit_amount = fields.Float(
        string="Ganancia", digits=(10, 2), compute="_compute_profit_amount", store=True
    )

    # --- DATOS DE TRANSFERENCIA AL PROVEEDOR ---
    provider_id = fields.Many2one("signature.provider", string="Proveedor")
    bank_code = fields.Selection(
        [
            ("PIC", "Banco Pichincha"),
            ("BDG", "Banco Guayaquil"),
            ("PRO", "Produbanco"),
            ("BDP", "Banco del Pacífico"),
            ("JEP", "Cooperativoa JEP"),
            ("OTR", "Otro Banco"),
        ],
        string="Banco a tranferir",
    )
    transfer_number = fields.Char(string="No. Comprobante")
    transfer_formatted = fields.Char(
        string="# Transferencia", compute="_compute_transfer_formatted", store=True
    )

    notes = fields.Text(string="Observaciones")

    @api.depends("person_type", "first_name", "last_name", "company_name")
    def _compute_full_name(self):
        for rec in self:
            natural_name = f"{rec.first_name or ''} {rec.last_name or ''}".strip()
            if rec.person_type == "legal_entity" and rec.company_name:
                rec.full_name = (
                    f"{rec.company_name} ({natural_name})"
                    if natural_name
                    else rec.company_name
                )
            else:
                rec.full_name = natural_name

    @api.depends("signature_type_id", "validity_id", "is_renewal")
    def _compute_tariff_id(self):
        Tariff = self.env["signature.tariff"]
        for rec in self:
            if rec.signature_type_id and rec.validity_id:
                rec.tariff_id = Tariff.search(
                    [
                        ("signature_type_id", "=", rec.signature_type_id.id),
                        ("validity_id", "=", rec.validity_id.id),
                        ("is_renewal", "=", rec.is_renewal),
                    ],
                    limit=1,
                )
            else:
                rec.tariff_id = False

    def _get_pricing_values(self):
        """Calcula costo al proveedor y precio final según tarifa, dispositivo y promoción."""
        self.ensure_one()
        base_cost = self.tariff_id.cost_to_pay if self.tariff_id else 0.0
        final_price = self.tariff_id.suggested_price if self.tariff_id else 0.0

        if self.include_device and self.signature_type_id.requires_device:
            base_cost += self.signature_type_id.device_cost
            final_price += self.signature_type_id.device_cost

        if self.promotion_id:
            promo = self.promotion_id
            if promo.override_cost_to_pay > 0:
                base_cost = promo.override_cost_to_pay
            if promo.discount_type == "fixed_price":
                final_price = promo.promo_value
            elif promo.discount_type == "percentage":
                final_price = round(final_price * (1 - (promo.promo_value / 100.0)), 2)
            elif promo.discount_type == "fixed_discount":
                final_price = max(0.0, final_price - promo.promo_value)

        return {"amount_to_pay": base_cost, "total_amount": final_price}

    @api.onchange(
        "signature_type_id",
        "validity_id",
        "is_renewal",
        "promotion_id",
        "include_device",
        "is_manual_price",
    )
    def _onchange_pricing(self):
        if self.is_manual_price:
            return
        self.update(self._get_pricing_values())

    @api.depends("total_amount", "amount_to_pay")
    def _compute_profit_amount(self):
        for rec in self:
            rec.profit_amount = round(
                (rec.total_amount or 0.0) - (rec.amount_to_pay or 0.0), 2
            )

    @api.depends("provider_id", "bank_code", "transfer_number")
    def _compute_transfer_formatted(self):
        for rec in self:
            prov = rec.provider_id.code or ""
            bank = rec.bank_code or ""
            num = rec.transfer_number or ""
            if prov or bank or num:
                left = f"{prov}| " if prov else ""
                mid = f"{bank}: " if bank else ""
                rec.transfer_formatted = f"{left}{mid}{num}".strip()
            else:
                rec.transfer_formatted = ""

    @api.depends("issue_date", "validity_id")
    def _compute_expiration_date(self):
        for rec in self:
            if not rec.issue_date or not rec.validity_id:
                rec.expiration_date = False
                continue
            val = rec.validity_id.duration_value
            unit = rec.validity_id.duration_unit
            if unit == "days":
                rec.expiration_date = rec.issue_date + relativedelta(days=val)
            elif unit == "months":
                rec.expiration_date = rec.issue_date + relativedelta(months=val)
            else:
                rec.expiration_date = rec.issue_date + relativedelta(years=val)

    @api.constrains("tariff_id", "signature_type_id", "validity_id")
    def _check_tariff_availability(self):
        for rec in self:
            if rec.tariff_id and not rec.tariff_id.is_available:
                raise ValidationError(
                    _(
                        'La combinación "%s" con vigencia "%s" está marcada como No disponible'
                    )
                    % (rec.signature_type_id.name, rec.validity_id.name)
                )

    @api.constrains(
        "person_type",
        "identification_number",
        "first_name",
        "last_name",
        "address_city",
        "fingerprint_code",
        "has_ruc",
        "ruc_number",
        "company_name",
        "file_ids",
    )
    def _check_required_documents_and_fields(self):
        for rec in self:
            if rec.person_type == "natural":
                missing = []
                if not rec.identification_number:
                    missing.append("Número de Cédula")
                if not rec.first_name or not rec.last_name:
                    missing.append("Nombres y Apellidos")
                if not rec.address_city:
                    missing.append("Dirección / Ciudad")
                if not rec.fingerprint_code:
                    missing.append("Código Dactilar")
                if rec.has_ruc == "yes" and not rec.ruc_number:
                    missing.append("Número de RUC")
                if missing:
                    raise ValidationError(
                        _("Faltan requisitos obligatorios para Persona Natural: %s")
                        % ", ".join(missing)
                    )

            elif rec.person_type in ("legal_entity", "company_member"):
                file_types = set(rec.file_ids.filtered("file").mapped("file_type"))
                missing_docs = []
                if not rec.ruc_number:
                    missing_docs.append("Número de RUC de la empresa")
                if not {"id_card_front", "id_card_back"} <= file_types:
                    missing_docs.append(
                        "Foto de cédula de ambos lados del representante legal"
                    )
                if "selfie_photo" not in file_types:
                    missing_docs.append("Foto tipo Selfie del representante legal")
                if "ruc_document" not in file_types:
                    missing_docs.append("RUC de la empresa actualizado")
                if "appointment_document" not in file_types:
                    missing_docs.append("Nombramiento actualizado")
                if missing_docs:
                    person_label = dict(
                        self._fields["person_type"]._description_selection(self.env)
                    )[rec.person_type]
                    raise ValidationError(
                        _(
                            "Faltan requisitos obligatorios para %(person_type)s: %(missing)s",
                            person_type=person_label,
                            missing=", ".join(missing_docs),
                        )
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("Nuevo")) == _("Nuevo"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "signature.request"
                ) or _("Nuevo")
        records = super().create(vals_list)
        records._sync_partner()
        return records

    def write(self, vals):
        if "file_ids" in vals:
            self = self.with_context(signature_request_writing=True)
        return super().write(vals)

    # def _compute_access_url(self):
    #     for rec in self:
    #         rec.access_url = f"/my/signatures/{rec.id}"

    def _notify_portal_submission(self):
        """Avisa a los administradores de firmas que llegó una solicitud desde el portal."""
        group = self.env.ref(
            "ec_electronic_signature.group_signature_manager", raise_if_not_found=False
        )
        managers = (
            group.user_ids.filtered(
                lambda u: u.active and not u.share and u.partner_id.email
            )
            if group
            else self.env["res.users"]
        )
        for rec in self:
            body = Markup(
                _(
                    "Nueva solicitud recibida desde el portal: <b>%s</b> (%s), %s - %s.<br/>Correo: %s · Celular: %s"
                )
            ) % (
                rec.full_name or rec.email,
                rec.name,
                rec.signature_type_id.name,
                rec.validity_id.name,
                rec.email,
                rec.mobile,
            )
            rec.message_post(
                body=body,
                author_id=rec.partner_id.id or None,
                partner_ids=managers.partner_id.ids,
                # Nota interna: avisa a los administradores sin mostrarse en el portal del cliente
                subtype_xmlid="mail.mt_note",
            )
            if managers:
                rec.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=_("Revisar solicitud recibida desde el portal"),
                    user_id=managers[0].id,
                )

    def _sync_partner(self):
        """Crea o vincula el contacto en res.partner automáticamente."""
        Partner = self.env["res.partner"]
        for rec in self:
            if rec.partner_id:
                continue
            vat = (
                rec.ruc_number
                if (rec.person_type == "legal_entity" or rec.has_ruc == "yes")
                else rec.identification_number
            )
            partner = False
            if vat:
                partner = Partner.search([("vat", "=", vat)], limit=1)
            if not partner:
                partner = Partner.create(
                    {
                        "name": rec.full_name or rec.email,
                        "vat": vat,
                        "email": rec.email,
                        "phone": rec.mobile,
                        "street": rec.address_city,
                        "company_type": "company"
                        if rec.person_type == "legal_entity"
                        else "person",
                    }
                )
            rec.partner_id = partner.id

    def action_mark_issued(self):
        for rec in self:
            rec.write(
                {
                    "state": "issued",
                    "issue_date": rec.issue_date or fields.Date.context_today(self),
                    "expiration_notified": False,
                }
            )

    @api.model
    def _cron_notify_expiring_signatures(self):
        """Se ejecuta diariamente para alertar firmas que caducan en 30 o 7 días."""
        today = fields.Date.context_today(self)
        target_30 = today + relativedelta(days=30)
        target_7 = today + relativedelta(days=7)

        expiring = self.search(
            [
                ("state", "=", "issued"),
                ("expiration_date", "in", [target_30, target_7]),
                ("validity_id.duration_unit", "=", "years"),
            ]
        )
        template = self.env.ref(
            "ec_electronic_signature.mail_template_signature_expiring",
            raise_if_not_found=False,
        )
        for rec in expiring:
            days_left = (rec.expiration_date - today).days
            rec.activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=rec.expiration_date,
                summary=_("Firma electrónica próxima a caducar (%s días)") % days_left,
                note=Markup(
                    _(
                        "La firma de <b>%s</b> (%s - %s) caduca el <b>%s</b>. Contactar al cliente (%s) para renovación."
                    )
                )
                % (
                    rec.full_name,
                    rec.signature_type_id.name,
                    rec.validity_id.name,
                    rec.expiration_date,
                    rec.mobile,
                ),
                user_id=rec.user_id.id or self.env.user.id,
            )
            if template and rec.email:
                template.send_mail(
                    rec.id, email_layout_xmlid="mail.mail_notification_light"
                )
                rec.message_post(
                    body=_(
                        "Se envió al cliente (%(email)s) el aviso de caducidad (%(days)s días).",
                        email=rec.email,
                        days=days_left,
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        expiring.write({"expiration_notified": True})

        # Marcar como caducadas las que ya pasaron su fecha
        expired_recs = self.search(
            [
                ("state", "=", "issued"),
                ("expiration_date", "<", today),
            ]
        )
        expired_recs.write({"state": "expired"})
