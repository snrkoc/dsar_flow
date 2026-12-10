"""Fixed catalogue of typical processing activities, used to draft a register.

The AI only picks keys from this catalogue; every text that enters a fiche is written here,
reviewed by a person, and never generated. Each entry becomes a draft fiche to adapt.
Texts are in French, like the example fiche. Retention periods are typical suggestions, not
legal requirements: the organisation sets its own.
"""
import registre_check as rc

NONPROFIT, COMPANY, BOTH = "nonprofit", "company", "both"

CATALOGUE = {
    "members": {
        "audience": NONPROFIT,
        "hint": "membership, fees, general assembly",
        "name": "Gestion des membres",
        "purpose": "Gérer les adhésions, les cotisations et la communication avec les membres",
        "sub_purposes": ["Enregistrer les adhésions et les démissions", "Encaisser les cotisations",
                         "Convoquer l'assemblée générale"],
        "data_subjects": ["members", "committee"],
        "data_categories": [
            {"category": "identity", "description": "Nom, prénom, adresse, e-mail, téléphone",
             "retention": "Durée de l'adhésion, puis 2 ans"},
            {"category": "financial", "description": "Cotisations payées",
             "retention": "Durée de conservation des pièces comptables"}],
        "recipients": [{"type": "internal", "detail": "Comité"}],
        "security": ["access_control", "backup"],
    },
    "donors": {
        "audience": NONPROFIT,
        "hint": "donations, fundraising, tax receipts",
        "name": "Gestion des donateurs",
        "purpose": "Recevoir les dons, remercier les donateurs et établir les attestations de dons",
        "sub_purposes": ["Enregistrer les dons", "Envoyer les remerciements et attestations",
                         "Appels aux dons"],
        "data_subjects": ["donors"],
        "data_categories": [
            {"category": "identity", "description": "Nom, prénom, adresse, e-mail",
             "retention": "Jusqu'à 2 ans après le dernier don"},
            {"category": "financial", "description": "Montants et dates des dons, coordonnées bancaires",
             "retention": "Durée de conservation des pièces comptables"}],
        "recipients": [{"type": "internal", "detail": "Trésorier, comité"}],
        "security": ["access_control", "backup"],
    },
    "volunteers": {
        "audience": NONPROFIT,
        "hint": "volunteers, planning of missions",
        "name": "Gestion des bénévoles",
        "purpose": "Recruter, coordonner et remercier les bénévoles",
        "sub_purposes": ["Enregistrer les disponibilités", "Planifier les missions",
                         "Communiquer avec les bénévoles"],
        "data_subjects": ["volunteers"],
        "data_categories": [
            {"category": "identity", "description": "Nom, prénom, e-mail, téléphone, compétences",
             "retention": "Durée de l'engagement, puis 2 ans"}],
        "recipients": [{"type": "internal", "detail": "Coordinateur des bénévoles"}],
        "security": ["access_control"],
    },
    "beneficiaries": {
        "audience": NONPROFIT,
        "hint": "people the association helps or supports (social, health, advice)",
        "name": "Suivi des bénéficiaires",
        "purpose": "Accompagner et soutenir les personnes bénéficiaires des prestations",
        "sub_purposes": ["Ouvrir et suivre un dossier", "Organiser les prestations",
                         "Établir des statistiques anonymisées"],
        "data_subjects": ["beneficiaries"],
        "data_categories": [
            {"category": "identity", "description": "Nom, prénom, coordonnées",
             "retention": "Durée de l'accompagnement, puis à définir"},
            {"category": "personal_life", "description": "Situation personnelle et familiale "
             "utile à l'accompagnement", "retention": "Durée de l'accompagnement, puis à définir"}],
        "recipients": [{"type": "internal", "detail": "Collaborateurs et bénévoles chargés du suivi"}],
        "security": ["access_control", "backup", "traceability"],
        "check_sensitive": True,  # often health or social aid data: the person must look
    },
    "events": {
        "audience": NONPROFIT,
        "hint": "events, registrations, photos",
        "name": "Organisation d'événements",
        "purpose": "Gérer les inscriptions et l'organisation des événements",
        "sub_purposes": ["Enregistrer les inscriptions", "Informer les participants",
                         "Publier des photos avec accord"],
        "data_subjects": ["members", "other"],
        "data_categories": [
            {"category": "identity", "description": "Nom, prénom, e-mail, photos",
             "retention": "Jusqu'à 1 an après l'événement"}],
        "recipients": [{"type": "internal", "detail": "Comité d'organisation"}],
        "security": ["access_control"],
    },
    "customers": {
        "audience": COMPANY,
        "hint": "customers, orders, invoicing, support",
        "name": "Gestion des clients",
        "purpose": "Gérer les commandes, la facturation et le service après-vente",
        "sub_purposes": ["Traiter les commandes", "Facturer", "Répondre aux demandes du support"],
        "data_subjects": ["customers"],
        "data_categories": [
            {"category": "identity", "description": "Nom, adresse, e-mail, téléphone",
             "retention": "Durée de la relation commerciale, puis 2 ans"},
            {"category": "financial", "description": "Factures et paiements",
             "retention": "Durée de conservation des pièces comptables"}],
        "recipients": [{"type": "internal", "detail": "Service commercial"}],
        "security": ["access_control", "backup"],
    },
    "staff": {
        "audience": BOTH,  # associations with employees too
        "hint": "employees, payroll, absences",
        "name": "Gestion du personnel",
        "purpose": "Gérer les contrats de travail, les salaires et les absences",
        "sub_purposes": ["Établir les contrats", "Verser les salaires et les cotisations sociales",
                         "Gérer les vacances et les absences"],
        "data_subjects": ["staff"],
        "data_categories": [
            {"category": "identity", "description": "Nom, adresse, date de naissance, état civil",
             "retention": "Durée du contrat, puis selon les obligations légales"},
            {"category": "avs", "description": "Numéro AVS",
             "retention": "Durée du contrat, puis selon les obligations légales"},
            {"category": "financial", "description": "Salaire, coordonnées bancaires",
             "retention": "Durée de conservation des pièces comptables"}],
        "recipients": [{"type": "internal", "detail": "Ressources humaines"},
                       {"type": "partners", "detail": "Caisses de compensation et assurances sociales"}],
        "security": ["access_control", "backup", "encryption"],
        "check_sensitive": True,  # medical certificates for absences
    },
    "suppliers": {
        "audience": COMPANY,
        "hint": "suppliers, contacts, purchases",
        "name": "Gestion des fournisseurs",
        "purpose": "Gérer les achats et les contacts avec les fournisseurs",
        "sub_purposes": ["Passer les commandes", "Payer les factures"],
        "data_subjects": ["suppliers"],
        "data_categories": [
            {"category": "identity", "description": "Nom et coordonnées des personnes de contact",
             "retention": "Durée de la relation, puis 2 ans"},
            {"category": "financial", "description": "Factures, coordonnées bancaires",
             "retention": "Durée de conservation des pièces comptables"}],
        "recipients": [{"type": "internal", "detail": "Service des achats, comptabilité"}],
        "security": ["access_control"],
    },
    "recruitment": {
        "audience": COMPANY,
        "hint": "job applications",
        "name": "Recrutement",
        "purpose": "Sélectionner les candidats aux postes ouverts",
        "sub_purposes": ["Recevoir les candidatures", "Organiser les entretiens"],
        "data_subjects": ["applicants"],
        "data_categories": [
            {"category": "identity", "description": "CV, lettre de motivation, coordonnées",
             "retention": "Fin du processus de recrutement, sauf accord du candidat"}],
        "recipients": [{"type": "internal", "detail": "Ressources humaines, responsable du poste"}],
        "security": ["access_control"],
    },
    "newsletter": {
        "audience": BOTH,
        "hint": "newsletter, mailing list",
        "name": "Envoi de la newsletter",
        "purpose": "Informer les abonnés des activités et des nouvelles",
        "sub_purposes": ["Gérer les inscriptions et désinscriptions", "Envoyer la newsletter"],
        "data_subjects": ["subscribers"],
        "data_categories": [
            {"category": "identity", "description": "Nom, e-mail",
             "retention": "Jusqu'à la désinscription"}],
        "recipients": [{"type": "processors", "detail": "Fournisseur du service d'envoi d'e-mails"}],
        "security": ["access_control", "processor_control"],
    },
    "website": {
        "audience": BOTH,
        "hint": "website, contact form, statistics",
        "name": "Site web et formulaire de contact",
        "purpose": "Répondre aux messages reçus et mesurer la fréquentation du site",
        "sub_purposes": ["Répondre au formulaire de contact", "Statistiques de visite"],
        "data_subjects": ["users"],
        "data_categories": [
            {"category": "identity", "description": "Nom, e-mail, contenu du message",
             "retention": "Jusqu'à 1 an après la réponse"},
            {"category": "connection", "description": "Adresse IP, journaux du serveur",
             "retention": "Quelques mois"}],
        "recipients": [{"type": "processors", "detail": "Hébergeur du site"}],
        "security": ["software", "traceability", "processor_control"],
    },
    "accounting": {
        "audience": BOTH,
        "hint": "accounting, invoices, payments",
        "name": "Comptabilité",
        "purpose": "Tenir la comptabilité et conserver les pièces justificatives",
        "sub_purposes": ["Enregistrer les recettes et les dépenses", "Préparer les comptes annuels"],
        "data_subjects": ["other"],
        "data_categories": [
            {"category": "financial", "description": "Pièces comptables, paiements",
             "retention": "Durée légale de conservation des pièces comptables"}],
        "recipients": [{"type": "internal", "detail": "Trésorier ou comptabilité"},
                       {"type": "partners", "detail": "Fiduciaire, vérificateurs des comptes"}],
        "security": ["access_control", "backup"],
    },
}

FICHE_FIELDS = ("purpose", "sub_purposes", "data_subjects", "data_categories", "recipients",
                "security")


def entries_for(legal_form: str) -> list:
    """Catalogue keys that fit this legal form, in catalogue order."""
    audience = NONPROFIT if rc.is_nonprofit(legal_form) else COMPANY
    return [key for key, entry in CATALOGUE.items() if entry["audience"] in (audience, BOTH)]


def draft_fiche(key: str) -> dict:
    """Fields for storage.add_activity: name, purpose and the prefilled lists, status draft."""
    entry = CATALOGUE[key]
    fiche = {"name": entry["name"], "status": "draft"}
    for field in FICHE_FIELDS:
        value = entry[field]
        fiche[field] = [dict(item) for item in value] if field in (
            "data_categories", "recipients") else (list(value) if isinstance(value, list) else value)
    return fiche
