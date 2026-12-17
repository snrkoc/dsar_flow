"""Fixed texts of the consent forms (Consent forms tab).

Every sentence that appears on a printed form is written here and reviewed by a person; the
tool only fills in the organisation's own data from the RoPA, the organisation profile and
Processors and transfers. No AI. English and French; the French wording must be proofread by a
professional before the pilot (design decision D6). The forms speak to the person who signs, in plain words, without legal
references: the references are shown to the organisation in the tab (consent_forms.py).
"""
from i18n import N_

TEXTS = {
    "en": {
        "intro": ("{org} would like to use some of your personal data for the purposes "
                  "described below. We only do so if you agree. Please read this form and tick "
                  "the boxes you agree with."),
        "who": "Who is asking",
        "contact": "Contact for questions about your data: {contact}",
        "adviser": "Data protection adviser: {adviser}",
        "what_for": "What for",
        "what_data": "What data",
        "sensitive_line": "Including sensitive data: {items}.",
        "who_receives": "Who receives the data",
        "only_us": "Only our own team.",
        "processors": "Service providers who handle the data for us: {names}.",
        "abroad": "Data are also sent to: {countries}.",
        "abroad_safeguard": "{country} ({protection})",
        "adequate": "a country with adequate protection recognised by Switzerland",
        "safeguarded": "protected by contract clauses or other safeguards",
        "how_long": "How long we keep the data",
        "agree_box": "I agree: {item}.",
        "agree_purpose": "I agree that {org} uses my data for this purpose: {purpose}.",
        "explicit_box": ("I expressly agree that {org} uses the following sensitive data about "
                         "me for this purpose: {items}."),
        "explicit_box_minor": ("I expressly agree that {org} uses the following sensitive data "
                               "about me or my child for this purpose: {items}."),
        "your_choice": "Your choice and your rights",
        "voluntary": ("Your consent is voluntary. You can tick some boxes and leave others "
                      "empty. If you do not tick a box, we do not use your data for that "
                      "purpose."),
        "withdraw": ("You can withdraw your consent at any time, as easily as you gave it: "
                     "{how}. Withdrawing does not make the earlier use of your data unlawful."),
        "rights": ("You can ask us at any time which data we hold about you, and ask us to "
                   "correct or delete them."),
        "notice": "More information about how we use personal data: {where}.",
        "signature": "Signature",
        "name_line": "First name and last name",
        "place_date": "Place and date",
        "sign_line": "Signature",
        "minor_title": "If the person is a child or a young person",
        "minor_text": ("A parent or another legal representative signs for a child. A young "
                       "person who is able to understand what this form means signs as well."),
        "child_name": "Name of the child or young person",
        "child_sign": "Signature of the child or young person (if able to understand the form)",
        "parent_name": "Name of the parent or legal representative",
        "parent_sign": "Signature of the parent or legal representative",
        "office_title": "For the organisation",
        "office_text": ("Received on ............ by ............ Keep this form here: {where}."),
        "draft_mark": "DRAFT - not approved yet",
        "draft_version": "draft",
        "footer": "{title} - version {version} - page {page}",
    },
    "fr": {
        "intro": ("{org} souhaite utiliser certaines de vos données personnelles pour les buts "
                  "décrits ci-dessous. Nous ne le faisons que si vous êtes d'accord. Veuillez lire "
                  "ce formulaire et cocher les cases avec lesquelles vous êtes d'accord."),
        "who": "Qui vous le demande",
        "contact": "Contact pour vos questions sur vos données\u00a0: {contact}",
        "adviser": "Conseiller à la protection des données\u00a0: {adviser}",
        "what_for": "Dans quel but",
        "what_data": "Quelles données",
        "sensitive_line": "Y compris des données sensibles\u00a0: {items}.",
        "who_receives": "Qui reçoit les données",
        "only_us": "Uniquement notre propre équipe.",
        "processors": "Prestataires qui traitent les données pour nous\u00a0: {names}.",
        "abroad": "Les données sont aussi communiquées vers\u00a0: {countries}.",
        "abroad_safeguard": "{country} ({protection})",
        "adequate": "un pays dont la protection est reconnue adéquate par la Suisse",
        "safeguarded": "protégées par des clauses contractuelles ou d'autres garanties",
        "how_long": "Combien de temps nous gardons les données",
        "agree_box": "J'accepte\u00a0: {item}.",
        "agree_purpose": "J'accepte que {org} utilise mes données dans ce but\u00a0: {purpose}.",
        "explicit_box": ("J'accepte expressément que {org} utilise dans ce but les données "
                         "sensibles suivantes me concernant\u00a0: {items}."),
        "explicit_box_minor": ("J'accepte expressément que {org} utilise dans ce but les "
                               "données sensibles suivantes me concernant ou concernant mon "
                               "enfant\u00a0: {items}."),
        "your_choice": "Votre choix et vos droits",
        "voluntary": ("Votre consentement est libre. Vous pouvez cocher certaines cases et en "
                      "laisser d'autres vides. Si vous ne cochez pas une case, nous n'utilisons "
                      "pas vos données dans ce but."),
        "withdraw": ("Vous pouvez retirer votre consentement à tout moment, aussi facilement "
                     "que vous l'avez donné\u00a0: {how}. Le retrait ne rend pas illicite "
                     "l'utilisation antérieure de vos données."),
        "rights": ("Vous pouvez nous demander à tout moment quelles données nous détenons sur "
                   "vous, et nous demander de les rectifier ou de les effacer."),
        "notice": ("Plus d'informations sur la manière dont nous utilisons les données "
                   "personnelles\u00a0: {where}."),
        "signature": "Signature",
        "name_line": "Prénom et nom",
        "place_date": "Lieu et date",
        "sign_line": "Signature",
        "minor_title": "Si la personne est un enfant ou un jeune",
        "minor_text": ("Un parent ou un autre représentant légal signe pour un enfant. Un jeune "
                       "capable de comprendre la portée de ce formulaire signe également."),
        "child_name": "Nom de l'enfant ou du jeune",
        "child_sign": ("Signature de l'enfant ou du jeune (s'il est capable de comprendre le "
                       "formulaire)"),
        "parent_name": "Nom du parent ou du représentant légal",
        "parent_sign": "Signature du parent ou du représentant légal",
        "office_title": "Pour l'organisation",
        "office_text": ("Reçu le ............ par ............ Conserver ce formulaire ici\u00a0: "
                        "{where}."),
        "draft_mark": "PROJET - pas encore approuvé",
        "draft_version": "projet",
        "footer": "{title} - version {version} - page {page}",
    },
}

# Plain words for the RoPA categories (the form speaks to the person, not to the organisation).
SENSITIVE_WORDS = {
    "en": {
        "beliefs": "data on religious, philosophical, political or trade union views or "
                   "activities",
        "health": "data on health, the private sphere or racial or ethnic origin",
        "genetic": "genetic data",
        "biometric": "biometric data (for example a fingerprint or face scan)",
        "prosecution": "data on criminal or administrative proceedings or sanctions",
        "social_aid": "data on social assistance measures",
    },
    "fr": {
        "beliefs": ("des données sur les opinions ou activités religieuses, philosophiques, "
                    "politiques ou syndicales"),
        "health": ("des données sur la santé, la sphère intime ou l'appartenance à une race ou "
                   "à une ethnie"),
        "genetic": "des données génétiques",
        "biometric": ("des données biométriques (par exemple une empreinte digitale ou un scan "
                      "du visage)"),
        "prosecution": "des données sur des poursuites ou sanctions pénales et administratives",
        "social_aid": "des données sur des mesures d'aide sociale",
    },
}

# Questions and answers shown in the tab (for the organisation, not on the form).
FAQ = [
    (N_("When do we need consent?"),
     N_("Only when no other ground applies. Much of what an association does needs no consent: "
     "managing memberships or a contract, keeping accounts, meeting legal duties. Consent is "
     "typical for a newsletter to non-members, photos published online, health information "
     "for a camp, or sharing data with partners. Consent is one ground of justification "
     "among others: an overriding private or public interest or the law can also justify a "
     "processing."),
     N_("FADP art. 31 para. 1 and 2")),
    (N_("What makes a consent valid?"),
     N_("It must be given freely, for one or more specific purposes, after clear information. "
     "That is why the form has one box per purpose, the boxes are empty, and people can tick "
     "some and leave others. If people must agree to take part, the consent is not free: use "
     "another ground (for example the membership contract) for what is really needed."),
     N_("FADP art. 6 para. 6; GDPR art. 7 para. 2 and 4")),
    (N_("What changes for sensitive data?"),
     N_("For sensitive data (for example health, religious or political views, social "
     "assistance) the consent must be express. The form adds a separate box that names these "
     "data. A signed paper form or a ticked box that names the data are both express."),
     N_("FADP art. 5 let. c and art. 6 para. 7 let. a; GDPR art. 9 para. 2 let. a")),
    (N_("Who signs for a child?"),
     N_("Swiss law sets no fixed age. A child who is able to understand what the form means "
     "(capacity of judgement) decides on their own personal data; for a younger child, a "
     "parent or legal representative decides. The form therefore has lines for both. For "
     "online services offered directly to children in the EU, the GDPR sets 16 years (or a "
     "lower age set by the EU country, never below 13)."),
     N_("Swiss Civil Code art. 16 and art. 19c para. 1; GDPR art. 8 para. 1")),
    (N_("Do we keep a list of who signed?"),
     N_("Not in Castrum DPO. Keep the signed forms where you record it in the RoPA (for example "
     "a binder in the office or a folder on your Swiss server), and note there how you can "
     "show that a person consented and how people withdraw. You must be able to show the "
     "consent if someone asks."),
     N_("GDPR art. 7 para. 1; FADP art. 6 para. 6")),
    (N_("What happens when someone withdraws?"),
     N_("Stop the processing based on that consent from then on, and note the withdrawal where "
     "the signed form is kept. What was done before stays lawful. Withdrawing must be as "
     "easy as giving consent: an e-mail or a note to the office is enough."),
     N_("GDPR art. 7 para. 3")),
    (N_("Why does the form say “Needs update”?"),
     N_("Something the form shows changed after its approval: an activity in the RoPA, a data "
     "processor or the organisation's details. Read the new text and approve a new version. "
     "Forms already signed stay valid for what they described; earlier versions are kept so "
     "you can show what people agreed to."),
     N_("FADP art. 6 para. 6")),
]
