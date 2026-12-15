{
    "name": "Gestión de solicitudes de firmas electrónicas",
    "summary": """
    Gestión de solicitudes de firma electrónica, promociones y pagos al proveedor
    """,
    "author": "JHC Solutions",
    "website": "https://www.daylicont.com",
    "category": "Services",
    "version": "20.0.1.0.0",
    "license": "LGPL-3",
    "depends": ["base", "mail", "portal", "website"],
    "data": [
        "security/security.xml",
        "security/ir.access.csv",
        "data/ir_sequence_data.xml",
        "data/signature_type_data.xml",
        "data/signature_validity_data.xml",
        "data/mail_template_data.xml",
        "data/ir_cron_data.xml",
        "data/portal_entry_data.xml",
        "views/signature_type.xml",
        "views/signature_validity.xml",
        "views/signature_tariff.xml",
        "views/signature_promotion.xml",
        "views/signature_request.xml",
        "views/signature_provider.xml",
        "views/portal_templates.xml",
        "wizard/signature_excel_wizard_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "ec_electronic_signature/static/src/interactions/**/*",
        ],
    },
}
