import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

/**
 * Muestra, oculta y marca como obligatorios los campos del formulario público
 * de solicitud de firma según el tipo de persona y si tiene RUC.
 *
 * En el HTML:
 *  - data-visible-for="<regla>": contenedor que solo se muestra si la regla se cumple.
 *    Sus campos se deshabilitan mientras está oculto (no se validan ni se envían).
 *  - data-required-for="<regla>": en un input/select lo vuelve obligatorio;
 *    en cualquier otro elemento (p. ej. el "*" de la etiqueta) lo muestra.
 *
 * Reglas: natural, company (jurídica o miembro de empresa), legal_entity, ruc.
 * El servidor repite todas las validaciones; esto solo mejora la experiencia.
 */
export class SignatureRequestForm extends Interaction {
    static selector = ".o_signature_request_form";

    dynamicContent = {
        "select[name='person_type'], select[name='has_ruc']": {
            "t-on-change": this.readState,
        },
        "[data-visible-for]": {
            "t-att-class": (el) => ({ "d-none": !this.matches(el.dataset.visibleFor) }),
        },
        "[data-visible-for] input, [data-visible-for] select": {
            "t-att-disabled": (el) => !this.matches(el.closest("[data-visible-for]").dataset.visibleFor),
        },
        "input[data-required-for], select[data-required-for]": {
            "t-att-required": (el) => this.matches(el.dataset.requiredFor),
        },
        ":not(input):not(select)[data-required-for]": {
            "t-att-class": (el) => ({ "d-none": !this.matches(el.dataset.requiredFor) }),
        },
    };

    setup() {
        this.readState();
    }

    readState() {
        this.personType = this.el.querySelector("select[name='person_type']")?.value || "natural";
        this.hasRuc = this.el.querySelector("select[name='has_ruc']")?.value === "yes";
    }

    /**
     * @param {string} rule
     * @returns {boolean}
     */
    matches(rule) {
        const isCompany = this.personType !== "natural";
        switch (rule) {
            case "natural":
                return !isCompany;
            case "company":
                return isCompany;
            case "legal_entity":
                return this.personType === "legal_entity";
            case "ruc":
                return isCompany || this.hasRuc;
            default:
                return true;
        }
    }
}

registry
    .category("public.interactions")
    .add("ec_electronic_signature.signature_request_form", SignatureRequestForm);
