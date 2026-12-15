import base64
import os

from werkzeug.exceptions import NotFound

from odoo import _, fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request
from odoo.tools import consteq

from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.portal.controllers.portal import pager as portal_pager

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB por archivo
MAX_OTHER_FILES = 5

# input del formulario -> (file_type, extensiones permitidas)
FILE_INPUT_MAP = {
    "file_id_front": ("id_card_front", ALLOWED_EXTENSIONS),
    "file_id_back": ("id_card_back", ALLOWED_EXTENSIONS),
    "file_selfie": ("selfie_photo", IMAGE_EXTENSIONS),
    "file_ruc_doc": ("ruc_document", ALLOWED_EXTENSIONS),
    "file_appointment_doc": ("appointment_document", ALLOWED_EXTENSIONS),
}

TEMPLATE_FORM = "ec_electronic_signature.portal_signature_request_template"
TEMPLATE_THANKS = "ec_electronic_signature.portal_signature_request_thanks"
CAPTCHA_ACTION = "signature_request"


def _to_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


class SignaturePortalController(http.Controller):
    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def _get_available_promotions(self):
        today = fields.Date.context_today(request.env.user)
        return (
            request.env["signature.promotion"]
            .sudo()
            .search(
                [
                    ("date_start", "<=", today),
                    ("date_end", ">=", today),
                ]
            )
        )

    def _get_form_context_data(self, extra=None):
        Request = request.env["signature.request"]
        data = {
            "signature_types": request.env["signature.type"].sudo().search([]),
            "validities": request.env["signature.validity"].sudo().search([]),
            "promotions": self._get_available_promotions(),
            "person_types": Request._fields["person_type"]._description_selection(
                request.env
            ),
            "errors": [],
            "form_data": {},
        }
        if extra:
            data.update(extra)
        return data

    def _render_form_with_errors(self, errors, post):
        if request.httprequest.files:
            errors = errors + [
                _("Por seguridad, debes volver a adjuntar los documentos.")
            ]
        values = self._get_form_context_data({"errors": errors, "form_data": post})
        return request.render(TEMPLATE_FORM, values)

    def _read_upload(self, uploaded, allowed_extensions, errors):
        """Devuelve (filename, contenido base64) o None, acumulando errores."""
        if not uploaded or not uploaded.filename:
            return None
        filename = os.path.basename(uploaded.filename)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in allowed_extensions:
            errors.append(
                _(
                    'El archivo "%(name)s" no tiene un formato permitido (%(formats)s).',
                    name=filename,
                    formats=", ".join(sorted(allowed_extensions)),
                )
            )
            return None
        content = uploaded.read(MAX_FILE_SIZE + 1)
        if not content:
            return None
        if len(content) > MAX_FILE_SIZE:
            errors.append(
                _(
                    'El archivo "%(name)s" supera el tamaño máximo de %(size)s MB.',
                    name=filename,
                    size=MAX_FILE_SIZE // (1024 * 1024),
                )
            )
            return None
        return filename, base64.b64encode(content)

    def _extract_uploaded_files(self, errors):
        files = request.httprequest.files
        file_commands = []
        for input_name, (file_type, extensions) in FILE_INPUT_MAP.items():
            result = self._read_upload(files.get(input_name), extensions, errors)
            if result:
                file_commands.append(
                    fields.Command.create(
                        {
                            "file_type": file_type,
                            "filename": result[0],
                            "file": result[1],
                        }
                    )
                )

        others = [f for f in files.getlist("file_other") if f and f.filename]
        if len(others) > MAX_OTHER_FILES:
            errors.append(
                _(
                    "Puedes adjuntar como máximo %s documentos adicionales.",
                    MAX_OTHER_FILES,
                )
            )
            others = []
        for uploaded in others:
            result = self._read_upload(uploaded, ALLOWED_EXTENSIONS, errors)
            if result:
                file_commands.append(
                    fields.Command.create(
                        {
                            "file_type": "other",
                            "filename": result[0],
                            "file": result[1],
                        }
                    )
                )
        return file_commands

    # -------------------------------------------------------------------------
    # Rutas
    # -------------------------------------------------------------------------
    @http.route(
        ["/my/signatures/new", "/firma/solicitud"],
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def portal_signature_request_form(self, **kwargs):
        return request.render(TEMPLATE_FORM, self._get_form_context_data())

    @http.route(
        ["/my/signatures/submit", "/firma/solicitud/enviar"],
        type="http",
        auth="public",
        website=True,
        methods=["POST"],
        csrf=True,
        sitemap=False,
    )
    def portal_signature_request_submit(self, **post):
        env = request.env

        # Captcha (reCAPTCHA v3 o Cloudflare Turnstile, el que esté configurado).
        # Se verifica aquí y no con captcha= en la ruta para poder mostrar el
        # error dentro del formulario en lugar de una página de error.
        try:
            env["ir.http"]._verify_request_recaptcha_token(CAPTCHA_ACTION)
        except (UserError, ValidationError) as exc:
            return self._render_form_with_errors([exc.args[0]], post)

        errors = []

        person_type = post.get("person_type") or "natural"
        valid_person_types = dict(
            env["signature.request"]._fields["person_type"]._description_selection(env)
        )
        if person_type not in valid_person_types:
            errors.append(_("El tipo de persona no es válido."))

        email = (post.get("email") or "").strip()
        mobile = (post.get("mobile") or "").strip()
        if not email:
            errors.append(_("El correo electrónico es obligatorio."))
        if not mobile:
            errors.append(_("El número de celular es obligatorio."))

        signature_type = (
            env["signature.type"]
            .sudo()
            .browse(_to_int(post.get("signature_type_id")))
            .exists()
        )
        validity = (
            env["signature.validity"]
            .sudo()
            .browse(_to_int(post.get("validity_id")))
            .exists()
        )
        if (
            not signature_type
            or not signature_type.active
            or not validity
            or not validity.active
        ):
            errors.append(_("Debes seleccionar el tipo de firma y la vigencia."))

        promotion = env["signature.promotion"]
        promotion_id = _to_int(post.get("promotion_id"))
        if promotion_id:
            promotion = self._get_available_promotions().filtered(
                lambda p: (
                    p.id == promotion_id
                    and (
                        not p.signature_type_id or p.signature_type_id == signature_type
                    )
                    and (not p.validity_id or p.validity_id == validity)
                )
            )
            if not promotion:
                errors.append(
                    _(
                        "La promoción seleccionada no está vigente o no aplica a la firma elegida."
                    )
                )

        is_renewal = bool(post.get("is_renewal"))
        include_device = bool(post.get("include_device"))

        file_commands = self._extract_uploaded_files(errors)

        if errors:
            return self._render_form_with_errors(errors, post)

        user = env.user
        partner = user.partner_id if not user._is_public() else env["res.partner"]

        vals = {
            "origin_channel": "portal",
            "state": "draft",
            "partner_id": partner.id,
            "user_id": False,
            "person_type": person_type,
            "identification_number": (post.get("identification_number") or "").strip(),
            "first_name": (post.get("first_name") or "").strip(),
            "last_name": (post.get("last_name") or "").strip(),
            "company_name": (post.get("company_name") or "").strip(),
            "address_city": (post.get("address_city") or "").strip(),
            "fingerprint_code": (post.get("fingerprint_code") or "").strip(),
            "has_ruc": "yes" if post.get("has_ruc") == "yes" else "no",
            "ruc_number": (post.get("ruc_number") or "").strip(),
            "email": email,
            "mobile": mobile,
            "signature_type_id": signature_type.id,
            "validity_id": validity.id,
            "is_renewal": is_renewal,
            "include_device": include_device,
            "promotion_id": promotion.id,
            "notes": (post.get("notes") or "").strip(),
            "file_ids": file_commands,
        }

        SignatureRequest = env["signature.request"].sudo()
        # Mismo cálculo de precios que el formulario interno
        pricing_vals = {k: v for k, v in vals.items() if k != "file_ids"}
        vals.update(SignatureRequest.new(pricing_vals)._get_pricing_values())

        try:
            # El savepoint deshace la inserción si falla una validación; sin él,
            # la solicitud incompleta quedaría guardada al terminar la petición.
            with env.cr.savepoint():
                new_request = SignatureRequest.create(vals)
        except ValidationError as exc:
            return self._render_form_with_errors([exc.args[0]], post)

        new_request._notify_portal_submission()
        # Post/Redirect/Get: al recargar la página de confirmación no se reenvía
        # el formulario. El token impide ver solicitudes ajenas cambiando el id.
        token = new_request._portal_ensure_token()
        return request.redirect(
            f"/firma/solicitud/{new_request.id}/gracias?access_token={token}"
        )

    @http.route(
        "/firma/solicitud/<int:request_id>/gracias",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def portal_signature_request_thanks(self, request_id, access_token=None, **kwargs):
        signature_request = (
            request.env["signature.request"].sudo().browse(request_id).exists()
        )
        if (
            not signature_request
            or not access_token
            or not signature_request.access_token
            or not consteq(signature_request.access_token, access_token)
        ):
            raise NotFound()
        return request.render(TEMPLATE_THANKS, {"signature_request": signature_request})


class SignatureCustomerPortal(CustomerPortal):
    """Sección "Firmas electrónicas" en /my para que el cliente siga sus solicitudes."""

    _signature_items_per_page = 20

    def _prepare_portal_counter_values(self, counter):
        if counter == "signature_request_count":
            return "signature.request", [], "read"
        return super()._prepare_portal_counter_values(counter)

    def _get_signature_searchbar_sortings(self):
        return {
            "date": {
                "label": _("Más recientes"),
                "order": "request_date desc, id desc",
            },
            "name": {"label": _("Número"), "order": "name desc, id desc"},
            "expiration": {
                "label": _("Fecha de caducidad"),
                "order": "expiration_date asc, id desc",
            },
        }

    def _get_signature_searchbar_filters(self):
        return {
            "all": {"label": _("Todas"), "domain": []},
            "open": {
                "label": _("En trámite"),
                "domain": [("state", "in", ("draft", "pending_payment", "in_process"))],
            },
            "issued": {"label": _("Emitidas"), "domain": [("state", "=", "issued")]},
            "expired": {"label": _("Caducadas"), "domain": [("state", "=", "expired")]},
        }

    @http.route(
        ["/my/signatures", "/my/signatures/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def portal_my_signature_requests(self, page=1, sortby=None, filterby=None, **kw):
        values = self._prepare_portal_layout_values()
        SignatureRequest = request.env["signature.request"]

        searchbar_sortings = self._get_signature_searchbar_sortings()
        searchbar_filters = self._get_signature_searchbar_filters()
        if sortby not in searchbar_sortings:
            sortby = "date"
        if filterby not in searchbar_filters:
            filterby = "all"
        domain = searchbar_filters[filterby]["domain"]

        # Búsqueda con los permisos del usuario: las reglas de registro limitan
        # el resultado a las solicitudes de su contacto o empresa.
        count = SignatureRequest.search_count(domain)
        pager = portal_pager(
            url="/my/signatures",
            url_args={"sortby": sortby, "filterby": filterby},
            total=count,
            page=page,
            step=self._signature_items_per_page,
        )
        signature_requests = SignatureRequest.search(
            domain,
            order=searchbar_sortings[sortby]["order"],
            limit=self._signature_items_per_page,
            offset=pager["offset"],
        )
        request.session["my_signature_requests_history"] = signature_requests.ids[:100]

        values.update(
            {
                # sudo solo para mostrar nombres de tipo/vigencia, que el portal no puede leer
                "signature_requests": signature_requests.sudo(),
                "page_name": "signature_request",
                "pager": pager,
                "default_url": "/my/signatures",
                "searchbar_sortings": searchbar_sortings,
                "sortby": sortby,
                "searchbar_filters": searchbar_filters,
                "filterby": filterby,
            }
        )
        return request.render(
            "ec_electronic_signature.portal_my_signature_requests", values
        )

    @http.route(
        ["/my/signatures/<int:request_id>"], type="http", auth="public", website=True
    )
    def portal_my_signature_request(self, request_id, access_token=None, **kw):
        try:
            request_sudo = self._document_check_access(
                "signature.request", request_id, access_token=access_token
            )
        except (AccessError, MissingError):
            return request.redirect("/my")

        values = self._get_page_view_values(
            request_sudo,
            access_token,
            {"signature_request": request_sudo, "page_name": "signature_request"},
            "my_signature_requests_history",
            False,
            **kw,
        )
        return request.render(
            "ec_electronic_signature.portal_my_signature_request", values
        )

    @http.route(
        ["/my/signatures/<int:request_id>/file/<int:file_id>"],
        type="http",
        auth="public",
        website=True,
    )
    def portal_my_signature_request_file(
        self, request_id, file_id, access_token=None, **kw
    ):
        try:
            request_sudo = self._document_check_access(
                "signature.request", request_id, access_token=access_token
            )
        except (AccessError, MissingError):
            return request.redirect("/my")

        file_sudo = request_sudo.file_ids.filtered(lambda f: f.id == file_id)
        if not file_sudo or not file_sudo.file:
            raise NotFound()
        stream = request.env["ir.binary"]._get_stream_from(
            file_sudo,
            "file",
            filename=file_sudo.filename,
            filename_field=None,
        )
        return stream.get_response(as_attachment=True)
