import base64
from io import BytesIO

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class SignatureExcelWizard(models.TransientModel):
    _name = "signature.excel.wizard"
    _description = "Asistente de Exportación a Excel - Solicitudes de Firma"

    date_from = fields.Date(string="Fecha desde")
    date_to = fields.Date(string="Fecha hasta")
    # Las opciones se toman del modelo para no desincronizarse si cambian
    person_type = fields.Selection(
        selection="_selection_person_type",
        string="Tipo de persona",
        default="all",
        required=True,
    )
    state = fields.Selection(
        selection="_selection_state",
        string="Estado",
        default="all",
        required=True,
    )
    user_id = fields.Many2one("res.users", string="Ingresado por")
    include_financials = fields.Boolean(string="Incluir costo y ganancia", default=True)
    include_tariff_sheet = fields.Boolean(
        string="Incluir hoja de tarifario", default=True
    )

    file_data = fields.Binary(string="Archivo excel", readonly=True)
    filename = fields.Char(string="Nombre de Archivo", readonly=True)

    @api.model
    def _selection_person_type(self):
        return [
            ("all", _("Todos")),
            *self.env["signature.request"]
            ._fields["person_type"]
            ._description_selection(self.env),
        ]

    @api.model
    def _selection_state(self):
        return [
            ("all", _("Todos los estados")),
            *self.env["signature.request"]
            ._fields["state"]
            ._description_selection(self.env),
        ]

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for wizard in self:
            if (
                wizard.date_from
                and wizard.date_to
                and wizard.date_from > wizard.date_to
            ):
                raise ValidationError(
                    _("La fecha desde no puede ser mayor a la fecha hasta.")
                )

    def _get_requests_domain(self):
        self.ensure_one()
        domain = []
        if self.date_from:
            domain.append(("request_date", ">=", self.date_from))
        if self.date_to:
            domain.append(("request_date", "<=", self.date_to))
        if self.person_type and self.person_type != "all":
            domain.append(("person_type", "=", self.person_type))
        if self.state and self.state != "all":
            domain.append(("state", "=", self.state))
        if self.user_id:
            domain.append(("user_id", "=", self.user_id.id))
        return domain

    def _check_valid_request(self, requests):
        if not requests and not self.include_tariff_sheet:
            raise UserError(
                _("No se encontraron solicitudes para los filtros seleccionados.")
            )

    def _get_report_headers(self):
        headers = ["No", "CEDULA", "NOMBRES", "CORREO", "CELULAR", "TOTAL"]
        if self.include_financials:
            headers.extend(["A PAGAR", "GANANCIA"])

        headers.extend(
            [
                "FECHA DE SOLICITUD",
                "TIPO DE FIRMA",
                "VIGENCIA",
                "RENOVACIÓN",
                "ESTADO",
                "OBSERVACIONES",
                "# TRANSFERENCIA",
            ]
        )

        return headers

    def _build_total(self, requests, workbook, sheet, headers, row_idx):
        if requests:
            # Los datos van de la fila 3 de Excel (índice 2) a la fila row_idx de Excel
            total_label_fmt = workbook.add_format(
                {
                    "bold": True,
                    "font_size": 10,
                    "align": "right",
                    "valign": "vcenter",
                    "bg_color": "#F2F2F2",
                    "top": 1,
                    "bottom": 2,
                    "border": 1,
                    "font_name": "Calibri",
                }
            )

            total_money_fmt = workbook.add_format(
                {
                    "bold": True,
                    "font_size": 10,
                    "align": "right",
                    "valign": "vcenter",
                    "bg_color": "#F2F2F2",
                    "top": 1,
                    "bottom": 2,
                    "border": 1,
                    "num_format": "#,##0.00",
                    "font_name": "Calibri",
                }
            )

            last_data_row = row_idx
            sheet.set_row(row_idx, 22)
            sheet.merge_range(row_idx, 0, row_idx, 4, "TOTALES", total_label_fmt)
            money_cols = [headers.index("TOTAL")]
            if self.include_financials:
                money_cols += [headers.index("A PAGAR"), headers.index("GANANCIA")]
            for money_col in money_cols:
                letter = xl_col_to_name(money_col)
                sheet.write_formula(
                    row_idx,
                    money_col,
                    f"=SUM({letter}3:{letter}{last_data_row})",
                    total_money_fmt,
                )

    def action_export_excel(self):
        self.ensure_one()
        requests = self.env["signature.request"].search(
            self._get_requests_domain(), order="request_date asc, id asc"
        )

        self._check_valid_request(requests)

        output = BytesIO()
        workbook = xlsxwriter.Workbook(output, {"in_memory": True})

        # --- ESTILOS ---
        title_fmt = workbook.add_format(
            {
                "bold": True,
                "font_size": 13,
                "align": "center",
                "valign": "vcenter",
                "font_name": "Calibri",
            }
        )
        header_fmt = workbook.add_format(
            {
                "bold": True,
                "font_size": 10,
                "align": "center",
                "valign": "vcenter",
                "bg_color": "#D9E1F2",
                "border": 1,
                "text_wrap": True,
                "font_name": "Calibri",
            }
        )
        cell_fmt = workbook.add_format(
            {"font_size": 10, "valign": "vcenter", "border": 1, "font_name": "Calibri"}
        )
        center_fmt = workbook.add_format(
            {
                "font_size": 10,
                "align": "center",
                "valign": "vcenter",
                "border": 1,
                "font_name": "Calibri",
            }
        )
        money_fmt = workbook.add_format(
            {
                "font_size": 10,
                "align": "right",
                "valign": "vcenter",
                "border": 1,
                "num_format": "#,##0.00",
                "font_name": "Calibri",
            }
        )
        cost_highlight_fmt = workbook.add_format(
            {
                "font_size": 10,
                "align": "right",
                "valign": "vcenter",
                "border": 1,
                "bg_color": "#D9D9D9",
                "num_format": "#,##0.00",
                "font_name": "Calibri",
            }
        )

        date_fmt = workbook.add_format(
            {
                "font_size": 10,
                "align": "center",
                "valign": "vcenter",
                "border": 1,
                "num_format": "dd/mm/yyyy",
                "font_name": "Calibri",
            }
        )

        # --- HOJA 1: SOLICITUD DE FIRMAS ---
        sheet = workbook.add_worksheet("SOLICITUD DE FIRMAS")
        sheet.set_landscape()
        sheet.freeze_panes(3, 0)

        headers = self._get_report_headers()
        state_labels = dict(
            self.env["signature.request"]
            ._fields["state"]
            ._description_selection(self.env)
        )

        sheet.merge_range(
            0, 0, 0, len(headers) - 1, "SOLICITUD DE FIRMAS ELECTRÓNICAS", title_fmt
        )
        sheet.set_row(0, 24)
        sheet.set_row(1, 28)

        for col_idx, h_text in enumerate(headers):
            sheet.write(1, col_idx, h_text, header_fmt)

        row_idx = 2
        for idx, rec in enumerate(requests, start=1):
            sheet.set_row(row_idx, 20)
            col = 0

            doc_id = (
                rec.ruc_number
                if (rec.person_type == "legal_entity" and rec.ruc_number)
                else (rec.identification_number or rec.ruc_number or "")
            )
            sheet.write(row_idx, col, idx, center_fmt)
            col += 1
            sheet.write(row_idx, col, doc_id, center_fmt)
            col += 1
            sheet.write(row_idx, col, rec.full_name or "", cell_fmt)
            col += 1
            sheet.write(row_idx, col, rec.email or "", cell_fmt)
            col += 1
            sheet.write(row_idx, col, rec.mobile or "", center_fmt)
            col += 1
            sheet.write(row_idx, col, rec.total_amount or 0.0, money_fmt)
            col += 1

            if self.include_financials:
                sheet.write(row_idx, col, rec.amount_to_pay or 0.0, cost_highlight_fmt)
                col += 1
                sheet.write(row_idx, col, rec.profit_amount or 0.0, money_fmt)
                col += 1

            if rec.request_date:
                sheet.write_datetime(row_idx, col, rec.request_date, date_fmt)
            else:
                sheet.write(row_idx, col, "", center_fmt)
            col += 1

            sheet.write(
                row_idx, col, (rec.signature_type_id.name or "").upper(), center_fmt
            )
            col += 1
            sheet.write(row_idx, col, (rec.validity_id.name or "").upper(), center_fmt)
            col += 1
            sheet.write(row_idx, col, "SÍ" if rec.is_renewal else "NO", center_fmt)
            col += 1
            sheet.write(
                row_idx, col, state_labels.get(rec.state, "").upper(), center_fmt
            )
            col += 1
            sheet.write(row_idx, col, rec.notes or "", cell_fmt)
            col += 1
            sheet.write(row_idx, col, rec.transfer_formatted or "", cell_fmt)
            col += 1

            row_idx += 1

        # Fila de totales con fórmulas Excel
        self._build_total(requests, workbook, sheet, headers, row_idx)

        # Ajuste de anchos de columna
        col_widths = [6, 16, 34, 28, 15, 12]
        if self.include_financials:
            col_widths.extend([12, 12])
        col_widths.extend([18, 16, 14, 14, 18, 26, 22])
        for c_idx, width in enumerate(col_widths):
            sheet.set_column(c_idx, c_idx, width)

        # --- HOJA 2: TARIFARIO / MATRIZ ---
        if self.include_tariff_sheet:
            t_sheet = workbook.add_worksheet("TARIFARIO")

            validities = self.env["signature.validity"].search([], order="sequence, id")
            types = self.env["signature.type"].search([], order="sequence, id")
            tariffs = self.env["signature.tariff"].search([])
            tariff_map = {
                (t.signature_type_id.id, t.validity_id.id, t.is_renewal): t
                for t in tariffs
            }

            unavailable_fmt = workbook.add_format(
                {
                    "bold": True,
                    "font_size": 10,
                    "align": "right",
                    "valign": "vcenter",
                    "bg_color": "#FF0000",
                    "font_color": "#FFFFFF",
                    "border": 1,
                    "num_format": "#,##0.00",
                    "font_name": "Calibri",
                }
            )

            # El costo al proveedor solo se muestra si se incluyen datos financieros
            matrices = [("PRECIO DE VENTA AL PÚBLICO (P.V.P.)", "suggested_price")]
            if self.include_financials:
                matrices.append(("PRECIO A PAGAR AL PROVEEDOR", "cost_to_pay"))

            last_col = max(len(validities), 1)
            t_row = 0
            for matrix_title, price_field in matrices:
                t_sheet.merge_range(t_row, 0, t_row, last_col, matrix_title, title_fmt)
                t_sheet.set_row(t_row, 24)
                t_row += 1
                t_sheet.set_row(t_row, 24)
                t_sheet.write(t_row, 0, "TIPO / MODALIDAD", header_fmt)
                for v_idx, val in enumerate(validities, start=1):
                    t_sheet.write(t_row, v_idx, val.name.upper(), header_fmt)
                t_row += 1

                for st in types:
                    for is_ren in (False, True):
                        label = f"{(st.name or '').upper()}{' (RENOVACIÓN)' if is_ren else ''}"
                        t_sheet.write(t_row, 0, label, cell_fmt)
                        for v_idx, val in enumerate(validities, start=1):
                            tariff = tariff_map.get((st.id, val.id, is_ren))
                            if not tariff:
                                t_sheet.write(t_row, v_idx, "-", center_fmt)
                            else:
                                fmt = (
                                    money_fmt
                                    if tariff.is_available
                                    else unavailable_fmt
                                )
                                t_sheet.write(t_row, v_idx, tariff[price_field], fmt)
                        t_row += 1
                t_row += 1  # fila en blanco entre matrices

            t_sheet.write(
                t_row,
                0,
                "En rojo: combinaciones no disponibles para emisión.",
                cell_fmt,
            )

            t_sheet.set_column(0, 0, 28)
            t_sheet.set_column(1, last_col, 14)

        workbook.close()
        output.seek(0)

        filename = f"solicitudes_firmas_{fields.Date.context_today(self)}.xlsx"
        self.write(
            {
                "file_data": base64.b64encode(output.read()),
                "filename": filename,
            }
        )

        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }
