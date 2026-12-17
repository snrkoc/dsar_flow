"""Fixed catalogue of typical processing activities, used to draft a register.

The AI only picks keys from this catalogue; every text that enters a fiche is written here,
reviewed by a person, and never generated. Each entry becomes a draft fiche to adapt.
Texts are in English for now (a French version of the app comes later). Retention periods are typical suggestions, not
legal requirements: the organisation sets its own.
"""
import registre_check as rc
from i18n import N_

NONPROFIT, COMPANY, BOTH = "nonprofit", "company", "both"
# Accounting records: 10 years from the end of the financial year (CO art. 958f para. 1; for
# associations through CC art. 69a). Checked on Fedlex on 17 December 2026.
ACCOUNTING_RETENTION = N_("10 years after the end of the financial year (CO art. 958f para. 1)")

CATALOGUE = {
    "members": {
        "audience": NONPROFIT,
        "hint": N_("membership, fees, general assembly"),
        "name": N_("Member management"),
        "purpose": N_("Manage memberships, fees and communication with members"),
        "sub_purposes": [N_("Record new members and resignations"), N_("Collect membership fees"),
                         N_("Convene the general assembly")],
        "data_subjects": ["members", "committee"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, first name, address, e-mail, phone"),
             "retention": N_("Duration of membership, then 2 years")},
            {"category": "financial", "description": N_("Fees paid"),
             "retention": ACCOUNTING_RETENTION}],
        "recipients": [{"type": "internal", "detail": N_("Committee")}],
        "security": ["access_control", "backup"],
    },
    "donors": {
        "audience": NONPROFIT,
        "hint": N_("donations, fundraising, tax receipts"),
        "name": N_("Donor management"),
        "purpose": N_("Receive donations, thank donors and issue donation receipts"),
        "sub_purposes": [N_("Record donations"), N_("Send thanks and receipts"),
                         N_("Fundraising appeals")],
        "data_subjects": ["donors"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, first name, address, e-mail"),
             "retention": N_("Up to 2 years after the last donation")},
            {"category": "financial", "description": N_("Amounts and dates of donations, bank details"),
             "retention": ACCOUNTING_RETENTION}],
        "recipients": [{"type": "internal", "detail": N_("Treasurer, committee")}],
        "security": ["access_control", "backup"],
    },
    "volunteers": {
        "audience": NONPROFIT,
        "hint": N_("volunteers, planning of missions"),
        "name": N_("Volunteer management"),
        "purpose": N_("Recruit, coordinate and thank volunteers"),
        "sub_purposes": [N_("Record availability"), N_("Plan assignments"),
                         N_("Communicate with volunteers")],
        "data_subjects": ["volunteers"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, first name, e-mail, phone, skills"),
             "retention": N_("Duration of the engagement, then 2 years")}],
        "recipients": [{"type": "internal", "detail": N_("Volunteer coordinator")}],
        "security": ["access_control"],
    },
    "beneficiaries": {
        "audience": NONPROFIT,
        "hint": N_("people the association helps or supports (social, health, advice)"),
        "name": N_("Beneficiary support"),
        "purpose": N_("Support the people who benefit from the services"),
        "sub_purposes": [N_("Open and follow up a case file"), N_("Organise the services"),
                         N_("Produce anonymised statistics")],
        "data_subjects": ["beneficiaries"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, first name, contact details"),
             "retention": N_("Duration of support, then to be defined")},
            {"category": "personal_life", "description": N_("Personal and family situation "
             "relevant to the support"), "retention": N_("Duration of support, then to be defined")}],
        "recipients": [{"type": "internal", "detail": N_("Staff and volunteers in charge of the support")}],
        "security": ["access_control", "backup", "traceability"],
        "check_sensitive": True,  # often health or social aid data: the person must look
    },
    "events": {
        "audience": NONPROFIT,
        "hint": N_("events, registrations, photos"),
        "name": N_("Event organisation"),
        "purpose": N_("Manage registrations and the organisation of events"),
        "sub_purposes": [N_("Record registrations"), N_("Inform participants"),
                         N_("Publish photos with consent")],
        "data_subjects": ["members", "other"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, first name, e-mail, photos"),
             "retention": N_("Up to 1 year after the event")}],
        "recipients": [{"type": "internal", "detail": N_("Organising committee")}],
        "security": ["access_control"],
    },
    "customers": {
        "audience": COMPANY,
        "hint": N_("customers, orders, invoicing, support"),
        "name": N_("Customer management"),
        "purpose": N_("Manage orders, invoicing and after-sales service"),
        "sub_purposes": [N_("Process orders"), N_("Invoice"), N_("Answer support requests")],
        "data_subjects": ["customers"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, address, e-mail, phone"),
             "retention": N_("Duration of the business relationship, then 2 years")},
            {"category": "financial", "description": N_("Invoices and payments"),
             "retention": ACCOUNTING_RETENTION}],
        "recipients": [{"type": "internal", "detail": N_("Sales team")}],
        "security": ["access_control", "backup"],
    },
    "staff": {
        "audience": BOTH,  # associations with employees too
        "hint": N_("employees, payroll, absences"),
        "name": N_("Staff management"),
        "purpose": N_("Manage employment contracts, salaries and absences"),
        "sub_purposes": [N_("Draw up contracts"), N_("Pay salaries and social contributions"),
                         N_("Manage holidays and absences")],
        "data_subjects": ["staff"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, address, date of birth, marital status"),
             "retention": N_("Duration of the contract, then as required by law")},
            {"category": "avs", "description": N_("AVS number"),
             "retention": N_("Duration of the contract, then as required by law")},
            {"category": "financial", "description": N_("Salary, bank details"),
             "retention": ACCOUNTING_RETENTION}],
        "recipients": [{"type": "internal", "detail": N_("Human resources")},
                       {"type": "partners", "detail": N_("Compensation funds and social insurers")}],
        "security": ["access_control", "backup", "encryption"],
        "check_sensitive": True,  # medical certificates for absences
    },
    "suppliers": {
        "audience": COMPANY,
        "hint": N_("suppliers, contacts, purchases"),
        "name": N_("Supplier management"),
        "purpose": N_("Manage purchases and contacts with suppliers"),
        "sub_purposes": [N_("Place orders"), N_("Pay invoices")],
        "data_subjects": ["suppliers"],
        "data_categories": [
            {"category": "identity", "description": N_("Names and details of contact persons"),
             "retention": N_("Duration of the relationship, then 2 years")},
            {"category": "financial", "description": N_("Invoices, bank details"),
             "retention": ACCOUNTING_RETENTION}],
        "recipients": [{"type": "internal", "detail": N_("Purchasing, accounting")}],
        "security": ["access_control"],
    },
    "recruitment": {
        "audience": BOTH,  # associations recruit staff and volunteers too
        "hint": N_("job and volunteer applications"),
        "name": N_("Recruitment"),
        "purpose": N_("Select candidates for open positions"),
        "sub_purposes": [N_("Receive applications"), N_("Organise interviews")],
        "data_subjects": ["applicants"],
        "data_categories": [
            {"category": "identity", "description": N_("CV, cover letter, contact details"),
             "retention": N_("End of the recruitment process, unless the candidate agrees")}],
        "recipients": [{"type": "internal", "detail": N_("Human resources, hiring manager")}],
        "security": ["access_control"],
    },
    "newsletter": {
        "audience": BOTH,
        "hint": N_("newsletter, mailing list"),
        "name": N_("Newsletter"),
        "purpose": N_("Inform subscribers about activities and news"),
        "sub_purposes": [N_("Manage subscriptions and unsubscriptions"), N_("Send the newsletter")],
        "data_subjects": ["subscribers"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, e-mail"),
             "retention": N_("Until unsubscription")}],
        "recipients": [{"type": "processors", "detail": N_("E-mail sending service provider")}],
        "security": ["access_control", "processor_control"],
    },
    "website": {
        "audience": BOTH,
        "hint": N_("website, contact form, statistics"),
        "name": N_("Website and contact form"),
        "purpose": N_("Answer messages received and measure website traffic"),
        "sub_purposes": [N_("Answer the contact form"), N_("Visitor statistics")],
        "data_subjects": ["users"],
        "data_categories": [
            {"category": "identity", "description": N_("Name, e-mail, content of the message"),
             "retention": N_("Up to 1 year after the answer")},
            {"category": "connection", "description": N_("IP address, server logs"),
             "retention": N_("A few months")}],
        "recipients": [{"type": "processors", "detail": N_("Website host")}],
        "security": ["software", "traceability", "processor_control"],
    },
    "accounting": {
        "audience": BOTH,
        "hint": N_("accounting, invoices, payments"),
        "name": N_("Accounting"),
        "purpose": N_("Keep the accounts and the supporting documents"),
        "sub_purposes": [N_("Record income and expenses"), N_("Prepare the annual accounts")],
        "data_subjects": ["other"],
        "data_categories": [
            {"category": "financial", "description": N_("Accounting records, payments"),
             "retention": ACCOUNTING_RETENTION}],
        "recipients": [{"type": "internal", "detail": N_("Treasurer or accounting")},
                       {"type": "partners", "detail": N_("Fiduciary, auditors")}],
        "security": ["access_control", "backup"],
    },
    "youth_activities": {
        "audience": NONPROFIT,
        "hint": N_("camps, courses or activities with children and young people"),
        "name": N_("Activities with children and young people"),
        "purpose": N_("Organise activities for children and young people and keep them safe"),
        "sub_purposes": [N_("Register participants with their parents' consent"),
                         N_("Contact parents in an emergency"), N_("Check the people who supervise")],
        "data_subjects": ["minors", "other"],
        "data_categories": [
            {"category": "identity", "description": N_("Child's name, age; parents' contact details"),
             "retention": N_("Up to 1 year after the activity")},
            {"category": "personal_life", "description": N_("Diet, emergency contacts and safety information"),
             "retention": N_("Until the end of the activity")}],
        "recipients": [{"type": "internal", "detail": N_("Activity leaders")}],
        "security": ["access_control"],
        "check_sensitive": True,  # health information about children
    },
    "photos_media": {
        "audience": BOTH,
        "hint": N_("photos and videos on the website and social media"),
        "name": N_("Photos, videos and social media"),
        "purpose": N_("Show the organisation's activities with photos and videos"),
        "sub_purposes": [N_("Take photos at events"), N_("Publish them on the website and social media"),
                         N_("Record consents and removal requests")],
        "data_subjects": ["members", "volunteers", "other"],
        "data_categories": [
            {"category": "identity", "description": N_("Photos, videos, names in captions"),
             "retention": N_("As long as published, removed on request")}],
        "recipients": [{"type": "other", "detail": N_("Public (website, social media)")}],
        "security": ["access_control"],
    },
    "grants_reporting": {
        "audience": NONPROFIT,
        "hint": N_("grant applications and reports to the canton, communes or foundations"),
        "name": N_("Grants and reporting to funders"),
        "purpose": N_("Apply for grants and report on their use to the funders"),
        "sub_purposes": [N_("Prepare grant applications"), N_("Report on the use of funds and results")],
        "data_subjects": ["beneficiaries", "staff", "other"],
        "data_categories": [
            {"category": "identity", "description": N_("Names or figures in reports (prefer "
             "anonymised figures)"), "retention": ACCOUNTING_RETENTION}],
        "recipients": [{"type": "partners", "detail": N_("Canton, communes, foundations that fund")}],
        "security": ["access_control"],
    },
    "board_assembly": {
        "audience": NONPROFIT,
        "hint": N_("board meetings, general assembly, minutes"),
        "name": N_("Board and general assembly"),
        "purpose": N_("Run the association's bodies as its statutes require"),
        "sub_purposes": [N_("Convene the board and the general assembly"),
                         N_("Keep minutes, attendance lists and votes"),
                         N_("Record who sits on the board and who may sign")],
        "data_subjects": ["committee", "members"],
        "data_categories": [
            {"category": "identity", "description": N_("Names, functions, contact details, "
             "attendance and votes in the minutes"),
             "retention": N_("Minutes: kept for the history of the association; contact "
                             "details: until the end of the mandate")}],
        "recipients": [{"type": "internal", "detail": N_("Board, members (minutes)")}],
        "security": ["access_control", "backup"],
    },
    "criminal_records": {
        "audience": NONPROFIT,
        "hint": N_("criminal record extracts of people who work with children"),
        "name": N_("Criminal record extracts"),
        "purpose": N_("Check that the people who work with children are suitable"),
        "sub_purposes": [N_("Ask for the extract before the engagement"),
                         N_("Note that the extract was seen and when")],
        "data_subjects": ["volunteers", "staff"],
        "data_categories": [
            {"category": "identity", "description": N_("Name and the date the extract was "
             "seen; keep no copy unless needed"),
             "retention": N_("Note kept for the duration of the engagement")}],
        "recipients": [{"type": "internal", "detail": N_("One person named by the board")}],
        "security": ["access_control"],
        "sensitive": ["prosecution"],  # data on criminal proceedings (FADP art. 5 let. c)
        "check_sensitive": True,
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
    if entry.get("sensitive"):  # sensitive by its very purpose (criminal record extracts)
        fiche["sensitive"] = list(entry["sensitive"])
    for field in FICHE_FIELDS:
        value = entry[field]
        fiche[field] = [dict(item) for item in value] if field in (
            "data_categories", "recipients") else (list(value) if isinstance(value, list) else value)
    return fiche
