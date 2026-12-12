"""Fixed catalogue of typical processing activities, used to draft a register.

The AI only picks keys from this catalogue; every text that enters a fiche is written here,
reviewed by a person, and never generated. Each entry becomes a draft fiche to adapt.
Texts are in English for now (a French version of the app comes later). Retention periods are typical suggestions, not
legal requirements: the organisation sets its own.
"""
import registre_check as rc

NONPROFIT, COMPANY, BOTH = "nonprofit", "company", "both"

CATALOGUE = {
    "members": {
        "audience": NONPROFIT,
        "hint": "membership, fees, general assembly",
        "name": "Member management",
        "purpose": "Manage memberships, fees and communication with members",
        "sub_purposes": ["Record new members and resignations", "Collect membership fees",
                         "Convene the general assembly"],
        "data_subjects": ["members", "committee"],
        "data_categories": [
            {"category": "identity", "description": "Name, first name, address, e-mail, phone",
             "retention": "Duration of membership, then 2 years"},
            {"category": "financial", "description": "Fees paid",
             "retention": "Retention period for accounting records"}],
        "recipients": [{"type": "internal", "detail": "Committee"}],
        "security": ["access_control", "backup"],
    },
    "donors": {
        "audience": NONPROFIT,
        "hint": "donations, fundraising, tax receipts",
        "name": "Donor management",
        "purpose": "Receive donations, thank donors and issue donation receipts",
        "sub_purposes": ["Record donations", "Send thanks and receipts",
                         "Fundraising appeals"],
        "data_subjects": ["donors"],
        "data_categories": [
            {"category": "identity", "description": "Name, first name, address, e-mail",
             "retention": "Up to 2 years after the last donation"},
            {"category": "financial", "description": "Amounts and dates of donations, bank details",
             "retention": "Retention period for accounting records"}],
        "recipients": [{"type": "internal", "detail": "Treasurer, committee"}],
        "security": ["access_control", "backup"],
    },
    "volunteers": {
        "audience": NONPROFIT,
        "hint": "volunteers, planning of missions",
        "name": "Volunteer management",
        "purpose": "Recruit, coordinate and thank volunteers",
        "sub_purposes": ["Record availability", "Plan assignments",
                         "Communicate with volunteers"],
        "data_subjects": ["volunteers"],
        "data_categories": [
            {"category": "identity", "description": "Name, first name, e-mail, phone, skills",
             "retention": "Duration of the engagement, then 2 years"}],
        "recipients": [{"type": "internal", "detail": "Volunteer coordinator"}],
        "security": ["access_control"],
    },
    "beneficiaries": {
        "audience": NONPROFIT,
        "hint": "people the association helps or supports (social, health, advice)",
        "name": "Beneficiary support",
        "purpose": "Support the people who benefit from the services",
        "sub_purposes": ["Open and follow up a case file", "Organise the services",
                         "Produce anonymised statistics"],
        "data_subjects": ["beneficiaries"],
        "data_categories": [
            {"category": "identity", "description": "Name, first name, contact details",
             "retention": "Duration of support, then to be defined"},
            {"category": "personal_life", "description": "Personal and family situation "
             "relevant to the support", "retention": "Duration of support, then to be defined"}],
        "recipients": [{"type": "internal", "detail": "Staff and volunteers in charge of the support"}],
        "security": ["access_control", "backup", "traceability"],
        "check_sensitive": True,  # often health or social aid data: the person must look
    },
    "events": {
        "audience": NONPROFIT,
        "hint": "events, registrations, photos",
        "name": "Event organisation",
        "purpose": "Manage registrations and the organisation of events",
        "sub_purposes": ["Record registrations", "Inform participants",
                         "Publish photos with consent"],
        "data_subjects": ["members", "other"],
        "data_categories": [
            {"category": "identity", "description": "Name, first name, e-mail, photos",
             "retention": "Up to 1 year after the event"}],
        "recipients": [{"type": "internal", "detail": "Organising committee"}],
        "security": ["access_control"],
    },
    "customers": {
        "audience": COMPANY,
        "hint": "customers, orders, invoicing, support",
        "name": "Customer management",
        "purpose": "Manage orders, invoicing and after-sales service",
        "sub_purposes": ["Process orders", "Invoice", "Answer support requests"],
        "data_subjects": ["customers"],
        "data_categories": [
            {"category": "identity", "description": "Name, address, e-mail, phone",
             "retention": "Duration of the business relationship, then 2 years"},
            {"category": "financial", "description": "Invoices and payments",
             "retention": "Retention period for accounting records"}],
        "recipients": [{"type": "internal", "detail": "Sales team"}],
        "security": ["access_control", "backup"],
    },
    "staff": {
        "audience": BOTH,  # associations with employees too
        "hint": "employees, payroll, absences",
        "name": "Staff management",
        "purpose": "Manage employment contracts, salaries and absences",
        "sub_purposes": ["Draw up contracts", "Pay salaries and social contributions",
                         "Manage holidays and absences"],
        "data_subjects": ["staff"],
        "data_categories": [
            {"category": "identity", "description": "Name, address, date of birth, marital status",
             "retention": "Duration of the contract, then as required by law"},
            {"category": "avs", "description": "AVS number",
             "retention": "Duration of the contract, then as required by law"},
            {"category": "financial", "description": "Salary, bank details",
             "retention": "Retention period for accounting records"}],
        "recipients": [{"type": "internal", "detail": "Human resources"},
                       {"type": "partners", "detail": "Compensation funds and social insurers"}],
        "security": ["access_control", "backup", "encryption"],
        "check_sensitive": True,  # medical certificates for absences
    },
    "suppliers": {
        "audience": COMPANY,
        "hint": "suppliers, contacts, purchases",
        "name": "Supplier management",
        "purpose": "Manage purchases and contacts with suppliers",
        "sub_purposes": ["Place orders", "Pay invoices"],
        "data_subjects": ["suppliers"],
        "data_categories": [
            {"category": "identity", "description": "Names and details of contact persons",
             "retention": "Duration of the relationship, then 2 years"},
            {"category": "financial", "description": "Invoices, bank details",
             "retention": "Retention period for accounting records"}],
        "recipients": [{"type": "internal", "detail": "Purchasing, accounting"}],
        "security": ["access_control"],
    },
    "recruitment": {
        "audience": BOTH,  # associations recruit staff and volunteers too
        "hint": "job and volunteer applications",
        "name": "Recruitment",
        "purpose": "Select candidates for open positions",
        "sub_purposes": ["Receive applications", "Organise interviews"],
        "data_subjects": ["applicants"],
        "data_categories": [
            {"category": "identity", "description": "CV, cover letter, contact details",
             "retention": "End of the recruitment process, unless the candidate agrees"}],
        "recipients": [{"type": "internal", "detail": "Human resources, hiring manager"}],
        "security": ["access_control"],
    },
    "newsletter": {
        "audience": BOTH,
        "hint": "newsletter, mailing list",
        "name": "Newsletter",
        "purpose": "Inform subscribers about activities and news",
        "sub_purposes": ["Manage subscriptions and unsubscriptions", "Send the newsletter"],
        "data_subjects": ["subscribers"],
        "data_categories": [
            {"category": "identity", "description": "Name, e-mail",
             "retention": "Until unsubscription"}],
        "recipients": [{"type": "processors", "detail": "E-mail sending service provider"}],
        "security": ["access_control", "processor_control"],
    },
    "website": {
        "audience": BOTH,
        "hint": "website, contact form, statistics",
        "name": "Website and contact form",
        "purpose": "Answer messages received and measure website traffic",
        "sub_purposes": ["Answer the contact form", "Visitor statistics"],
        "data_subjects": ["users"],
        "data_categories": [
            {"category": "identity", "description": "Name, e-mail, content of the message",
             "retention": "Up to 1 year after the answer"},
            {"category": "connection", "description": "IP address, server logs",
             "retention": "A few months"}],
        "recipients": [{"type": "processors", "detail": "Website host"}],
        "security": ["software", "traceability", "processor_control"],
    },
    "accounting": {
        "audience": BOTH,
        "hint": "accounting, invoices, payments",
        "name": "Accounting",
        "purpose": "Keep the accounts and the supporting documents",
        "sub_purposes": ["Record income and expenses", "Prepare the annual accounts"],
        "data_subjects": ["other"],
        "data_categories": [
            {"category": "financial", "description": "Accounting records, payments",
             "retention": "Legal retention period for accounting records"}],
        "recipients": [{"type": "internal", "detail": "Treasurer or accounting"},
                       {"type": "partners", "detail": "Fiduciary, auditors"}],
        "security": ["access_control", "backup"],
    },
    "youth_activities": {
        "audience": NONPROFIT,
        "hint": "camps, courses or activities with children and young people",
        "name": "Activities with children and young people",
        "purpose": "Organise activities for children and young people and keep them safe",
        "sub_purposes": ["Register participants with their parents' consent",
                         "Contact parents in an emergency", "Check the people who supervise"],
        "data_subjects": ["minors", "other"],
        "data_categories": [
            {"category": "identity", "description": "Child's name, age; parents' contact details",
             "retention": "Up to 1 year after the activity"},
            {"category": "personal_life", "description": "Diet, emergency contacts and safety information",
             "retention": "Until the end of the activity"}],
        "recipients": [{"type": "internal", "detail": "Activity leaders"}],
        "security": ["access_control"],
        "check_sensitive": True,  # health information about children
    },
    "photos_media": {
        "audience": BOTH,
        "hint": "photos and videos on the website and social media",
        "name": "Photos, videos and social media",
        "purpose": "Show the organisation's activities with photos and videos",
        "sub_purposes": ["Take photos at events", "Publish them on the website and social media",
                         "Record consents and removal requests"],
        "data_subjects": ["members", "volunteers", "other"],
        "data_categories": [
            {"category": "identity", "description": "Photos, videos, names in captions",
             "retention": "As long as published, removed on request"}],
        "recipients": [{"type": "other", "detail": "Public (website, social media)"}],
        "security": ["access_control"],
    },
    "grants_reporting": {
        "audience": NONPROFIT,
        "hint": "grant applications and reports to the canton, communes or foundations",
        "name": "Grants and reporting to funders",
        "purpose": "Apply for grants and report on their use to the funders",
        "sub_purposes": ["Prepare grant applications", "Report on the use of funds and results"],
        "data_subjects": ["beneficiaries", "staff", "other"],
        "data_categories": [
            {"category": "identity", "description": "Names or figures in reports (prefer "
             "anonymised figures)", "retention": "Retention period for accounting records"}],
        "recipients": [{"type": "partners", "detail": "Canton, communes, foundations that fund"}],
        "security": ["access_control"],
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
