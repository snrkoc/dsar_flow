"""Draft letters for the requester. Fixed wording (no model): the tool sends nothing."""
from datetime import date

import report
import storage

def closing(case) -> str:
    """Signature with the organisation that answers (case["controller"], else the demo one)."""
    controller = dict(case).get("controller") or report.CONTROLLER
    return ("Meilleures salutations,\n\n" + controller.split(",")[0]
            + "\nService de protection des données")
PASSWORD_CHANNEL_FR = {
    "SMS to the registered phone number": "SMS, au numéro de téléphone enregistré chez nous",
    "phone call": "appel téléphonique",
    "separate letter": "courrier séparé",
}


def _law_note(case) -> str:
    return {"nLPD": "l'art. 25 LPD", "GDPR": "l'art. 15 RGPD",
            "both": "l'art. 25 LPD et l'art. 15 RGPD"}[case["law"]]


def _delivery_paragraph(case) -> str:
    method, detail = case.get("delivery"), case.get("delivery_detail") or ""
    if method == "encrypted_email":
        channel = PASSWORD_CHANNEL_FR.get(detail, detail)
        return ("Le fichier joint est chiffré. Le mot de passe vous sera communiqué "
                f"séparément, par {channel}.")
    if method == "registered_post":
        return ("Cette réponse vous est envoyée par courrier recommandé avec accusé de "
                f"réception (référence : {detail}).")
    if method == "usb_in_person":
        return ("Les données vous seront remises en main propre sur une clé USB chiffrée, "
                "contre accusé de réception.")
    return ""


def answer_letter(case) -> str:
    """Cover letter that goes with the PDF report, depending on the DPO's decision."""
    case = dict(case)
    decision = case.get("decision") or "full"
    ground = report._ground_fr(case)
    note = case.get("decision_note") or ""
    lines = [f"Bonjour {case['requester']},", ""]
    if decision == "refused":
        lines += [f"Nous avons bien reçu votre demande d'accès du {case['received']}. Nous ne "
                  f"pouvons pas y donner suite, car {ground}.", f"Motif : {note}", "",
                  "Vous pouvez saisir le tribunal compétent ou dénoncer la situation au "
                  "Préposé fédéral à la protection des données et à la transparence (PFPDT)."]
    elif decision == "deferred":
        lines += [f"Nous avons bien reçu votre demande d'accès du {case['received']}. Nous "
                  f"reportons la communication des renseignements, car {ground}.",
                  f"Motif : {note}"]
    else:
        lines += [f"Nous avons bien reçu votre demande d'accès du {case['received']}. Vous "
                  f"trouverez en annexe notre réponse, conformément à {_law_note(case)}. "
                  "Elle contient les données vous concernant, les finalités, la durée de "
                  "conservation, l'origine des données, les destinataires et un lexique des "
                  "termes utilisés. Cette réponse est gratuite."]
        if decision == "partial":
            lines += ["", f"Certaines informations n'ont pas été communiquées, car {ground}.",
                      f"Motif : {note}"]
        delivery = _delivery_paragraph(case)
        if delivery:
            lines += ["", delivery]
    return "\n".join(lines + ["", closing(case)])


def extension_notice(case, new_due: date, reason: str) -> str:
    """Tell the requester, before the due date, that the answer will come later."""
    case = dict(case)
    return "\n".join([
        f"Bonjour {case['requester']},", "",
        f"Nous avons bien reçu votre demande d'accès du {case['received']}. Nous ne serons pas "
        f"en mesure d'y répondre dans le délai initial, fixé au {case['due']}.", "",
        f"Motif : {reason.strip() or '[à compléter]'}", "",
        f"Nous vous répondrons au plus tard le {new_due}.", "", closing(case)])


CHANNEL_FR = {"email": "par e-mail", "phone": "par téléphone", "post": "par courrier",
              "in_person": "en personne", "web_form": "par formulaire en ligne"}


def acknowledgement(case) -> str:
    """Receipt of the request: confirms the date, the deadline and that the answer is free."""
    case = dict(case)
    kind = "demande d'accès" if case.get("request_type") == "access" else "demande"
    how = CHANNEL_FR.get(case.get("channel") or "", "")
    lines = [f"Bonjour {case['requester']},", "",
             f"Nous avons bien reçu votre {kind} le {case['received']}"
             + (f" ({how})." if how else "."),
             f"Nous la traitons dans le délai légal : vous recevrez notre réponse au plus tard "
             f"le {case['due']}. Avant de vous répondre, nous vérifierons votre identité, "
             "sans vous demander de copie de pièce d'identité."]
    if case.get("request_type") in (None, "access"):
        lines.append("Notre réponse est en principe gratuite.")
    return "\n".join(lines + ["", closing(case)])


def identity_request(case) -> str:
    case = dict(case)
    return "\n".join([
        f"Bonjour {case['requester']},", "",
        f"Nous avons reçu votre demande le {case['received']}. Avant de la traiter, nous devons "
        "vérifier votre identité. Merci de nous écrire depuis l'adresse e-mail enregistrée chez "
        "nous ou de vous connecter à votre espace client. Nous ne vous demandons pas de copie "
        "de pièce d'identité.", "", closing(case)])
