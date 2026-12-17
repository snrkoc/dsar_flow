"""Fixed list of common tools offered in the setup wizard (step 5).

Each tool becomes a data processor entry in Processors and transfers. Only the country of the
provider's parent company is given here; where the data is stored (hosting country) stays empty
until the organisation checks its contract, because many providers offer Swiss or EU hosting
as an option. A foreign provider with Swiss servers is still flagged "possible disclosure
abroad, check" by processors.assess(). Countries as known on CHECKED; to be re-checked.
An empty country means "not checked yet": the organisation fills it in from its contract.
"""
from i18n import N_

CHECKED = "2026-12-12"

# Groups of tools, in the order of the wizard questions: key -> question text
GROUPS = {
    "office": N_("E-mail, documents and file sharing"),
    "newsletter": N_("Newsletter and mailing"),
    "payment": N_("Donations and online payments"),
    "admin": N_("Members, accounting or payroll"),
    "online": N_("Online forms, surveys, video calls and chat"),
}

# key -> (name, group, service type in processors.SERVICE_TYPES, provider's country)
TOOLS = {
    "microsoft365": ("Microsoft 365", "office", "email", "United States"),
    "google_workspace": ("Google Workspace", "office", "email", "United States"),
    "infomaniak": ("Infomaniak", "office", "email", "Switzerland"),
    "proton": ("Proton", "office", "email", "Switzerland"),
    "dropbox": ("Dropbox", "office", "cloud_storage", "United States"),
    "mailchimp": ("Mailchimp", "newsletter", "newsletter", "United States"),
    "brevo": ("Brevo", "newsletter", "newsletter", "France"),
    "twint": ("TWINT", "payment", "payment", "Switzerland"),
    "raisenow": ("RaiseNow", "payment", "payment", "Switzerland"),
    "stripe": ("Stripe", "payment", "payment", "United States"),
    "paypal": ("PayPal", "payment", "payment", "United States"),
    "bexio": ("bexio", "admin", "accounting", "Switzerland"),
    "abacus": ("Abacus", "admin", "accounting", "Switzerland"),
    "webling": ("Webling", "admin", "members", ""),
    "clubdesk": ("ClubDesk", "admin", "members", ""),
    "fiduciary": ("Fiduciary or external accountant", "admin", "accounting", ""),
    "google_forms": ("Google Forms", "online", "forms", "United States"),
    "zoom": ("Zoom", "online", "other", "United States"),
    "whatsapp": ("WhatsApp", "online", "other", "United States"),
}

# Which wizard activities (registre_catalogue keys) usually put data in each kind of service.
# The person corrects the links in Processors and transfers.
SERVICE_ACTIVITIES = {
    "email": "all",
    "cloud_storage": "all",
    "it_support": "all",
    "newsletter": ["newsletter", "events"],
    "payment": ["donors", "members", "events"],
    "accounting": ["accounting", "staff", "members", "donors"],
    "members": ["members", "board_assembly", "donors", "volunteers"],
    "hosting": ["website"],
    "forms": ["events", "volunteers", "recruitment"],
    "other": ["members", "volunteers", "events"],
}


def tools_in(group: str) -> dict:
    """Tools of one group: key -> name."""
    return {key: tool[0] for key, tool in TOOLS.items() if tool[1] == group}


def activities_for(service_type: str, chosen: list) -> list:
    """Wizard activities (catalogue keys) linked to a service of this type, among those chosen."""
    linked = SERVICE_ACTIVITIES.get(service_type, [])
    return list(chosen) if linked == "all" else [key for key in chosen if key in linked]
