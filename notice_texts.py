"""Fixed wording of the privacy notice and the cookie notice, one dictionary per language.

The language of a notice is chosen per notice, separately from the language of the tool.
English and French exist; German can be added as one more dictionary with the same keys (a
test checks that every language has every key). French uses the terms of the Swiss law: LPD,
OPDo, RGPD, responsable du traitement, sous-traitant, PFPDT, "al." and "let.".
Placeholders in braces are filled with str.format.
"""
import processors as pr
import registre_check as rc
from i18n import N_

LANGUAGES = {"en": N_("English"), "fr": N_("French")}  # names shown in the tool (English)

TEXTS = {
    "en": {
        "todo": "[To complete: {what}]",
        "colon": ": ",
        "todo_name": "name of the organisation",
        "privacy_title": "Privacy notice of {of_name}",
        "cookie_title": "Cookie notice of {of_name}",
        # About
        "s_about": "About this notice",
        "laws_both": "the Swiss Federal Act on Data Protection (FADP) and, where it applies, "
                     "the EU General Data Protection Regulation (GDPR)",
        "laws_fadp": "the Swiss Federal Act on Data Protection (FADP)",
        "intro": "This notice explains how {name} processes personal data{site}, and what "
                 "rights you have. It follows {laws}.",
        "intro_site": ", including on the website {website}",
        "audience": "It is meant for: {audience}.",
        "scope": "It covers the activities listed in section 2. Other activities may have "
                 "their own notice.",
        # Controller
        "s_controller": "Who is responsible for your data",
        "controller_is": "The data controller is:",
        "contact": "Contact: {contact}",
        "todo_address": "postal address",
        "todo_contact": "e-mail or phone",
        "adviser": "Our data protection adviser: {adviser}.",
        "eu_rep": "Our representative in the European Union: {rep}.",
        # Purposes
        "s_purposes": "What data we process and why",
        "purposes_intro": "We process personal data for the following purposes.",
        "todo_purposes": "the purposes, from the RoPA activities",
        "purpose": "Purpose: {purpose}",
        "purpose_subs": " (in particular: {subs})",
        "todo_purpose": "purpose",
        "people": "People concerned: {people}",
        "todo_people": "categories of people",
        "data": "Data: {data}",
        "todo_data": "categories of data",
        "sensitive": "This includes sensitive data: {items}.",
        "basis": "Legal basis (GDPR): {basis}",
        "basis_interest": ", namely: {interest}",
        "todo_interest": "which interest",
        "todo_basis": "legal basis",
        # Sources
        "s_sources": "Where the data comes from",
        "sources_direct": "We collect most personal data directly from you, for example when "
                          "you contact us, register or take part in our activities.",
        "sources_other": "We also receive data from other sources: {sources}.",
        "todo_sources": "which sources",
        # Recipients
        "s_recipients": "Who receives the data",
        "recipients_intro": "Within the limits of the purposes above, personal data may be "
                            "passed to:",
        "processors_intro": "We use service providers who process data on our behalf and on "
                            "our instructions (data processors):",
        "no_recipients": "We do not pass personal data to third parties, except where the law "
                         "requires it.",
        # Abroad
        "s_abroad": "Data disclosed abroad",
        "abroad_intro": "Some personal data is disclosed to, or can be accessed from, the "
                        "following countries:",
        "adequate": "a country with adequate data protection according to the Swiss Federal "
                    "Council (OPDo annex 1)",
        "protected_by": "protected by: {safeguards}",
        "todo_safeguard": "safeguard (FADP art. 16 para. 2) or derogation (art. 17)",
        "safeguard_copy": "You can ask us for a copy of the safeguards at the contact given "
                          "above.",
        "not_abroad": "We do not disclose personal data outside Switzerland.",
        # Retention
        "s_retention": "How long we keep the data",
        "retention_intro": "We keep personal data only as long as the purpose requires, or as "
                           "long as the law obliges us to. Then we delete or anonymise it.",
        "todo_retention": "retention period",
        # Security
        "s_security": "How we protect the data",
        "security_intro": "We protect personal data with technical and organisational measures "
                          "suited to the risk",
        "security_list": ", in particular:",
        # Rights
        "s_rights": "Your rights",
        "rights_intro": "You have the right to:",
        "rights": [
            "ask whether we process data about you and receive a copy (FADP art. 25)",
            "have inaccurate data corrected (FADP art. 32 para. 1)",
            "ask that we delete data, or stop a processing or a disclosure to third parties "
            "(FADP art. 32 para. 2)",
            "object to a processing (FADP art. 30 para. 2 let. b)",
            "receive data you gave us in a common electronic format, or have it sent to another "
            "organisation, where the conditions are met (FADP art. 28)",
        ],
        "gdpr_rights_intro": "Where the GDPR applies, you also have the rights to:",
        "gdpr_rights": "access (art. 15), rectification (art. 16), erasure (art. 17), "
                       "restriction of processing (art. 18), data portability (art. 20) and "
                       "objection (art. 21)",
        "gdpr_withdraw": "withdraw your consent at any time, without affecting what was done "
                         "before (art. 7 para. 3)",
        "gdpr_complaint": "lodge a complaint with a data protection supervisory authority, in "
                          "particular in the EU or EEA country where you live or work (art. 77)",
        "rights_contact": "To use your rights, write to {contact}. We may ask you to prove your "
                          "identity. You can also report a processing to the Federal Data "
                          "Protection and Information Commissioner (FDPIC, www.edoeb.admin.ch) "
                          "(FADP art. 49 para. 1).",
        "todo_request_contact": "contact for requests",
        # Automated decisions
        "s_automated": "Automated decisions",
        "automated_yes": "We make the following decisions based solely on automated processing: "
                         "{text}. You can ask to give your point of view and to have the "
                         "decision reviewed by a person (FADP art. 21 para. 2).",
        "todo_automated_text": "which decisions and their logic",
        "automated_no": "We do not make decisions about you based solely on automated "
                        "processing.",
        "todo_automated": "whether decisions are made solely by automated processing",
        # Website, law, changes
        "s_website": "Website and cookies",
        "website": "Our website {website} uses cookies and similar technologies. Our cookie "
                   "notice explains which ones and how you can refuse them.",
        "s_law": "Applicable law and place of jurisdiction",
        "s_changes": "Entry into force and changes",
        "changes": "This notice applies from {date}. We may update it when our processing "
                   "changes; the version published on our website or available from us applies.",
        # Cookie notice
        "c_s_what": "What cookies are",
        "c_what": "{name} uses cookies and similar technologies on the website {website}. A "
                  "cookie is a small file that a website stores on your device. Similar "
                  "technologies (pixels, local storage, scripts of other providers) work in the "
                  "same way. Some are essential for the website to work; you can refuse the "
                  "others.",
        "todo_website": "website address",
        "c_s_used": "Cookies we use",
        "todo_cookies": "list of cookies and tools used on the website",
        "c_kept": ". Kept for: {duration}",
        "c_s_choice": "Your choice",
        "c_essential": "Essential cookies are needed for the website to work. You can only "
                       "avoid them by not using the website.",
        "c_opt_in": "We set the other cookies only after you agree; no choice is made for you "
                    "in advance. You can withdraw your consent at any time{how}.",
        "c_opt_in_how": " through {methods}",
        "c_opt_out": "You can refuse the other cookies at any time through {methods}. The "
                     "website works without them.",
        "todo_refuse": "how to refuse",
        "or": ", or ",
        "c_s_abroad": "Providers abroad",
        "c_abroad": "Some cookies send data to providers in other countries:",
        "c_abroad_more": "Our privacy notice says how this data is protected.",
        "c_s_contact": "Contact and changes",
        "c_contact": "Questions about cookies: {contact}. Version of {date}.",
        "todo_email": "contact e-mail",
        "footer": "Drafted with Castrum DPO on {date}. Check and adapt before publishing.",
    },
    "fr": {
        "todo": "[À compléter : {what}]",
        "colon": " : ",
        "todo_name": "nom de l'organisation",
        "privacy_title": "Politique de confidentialité {of_name}",
        "cookie_title": "Politique en matière de cookies {of_name}",
        "s_about": "À propos de cette politique",
        "laws_both": "la loi fédérale sur la protection des données (LPD) et, lorsqu'il "
                     "s'applique, le règlement général sur la protection des données de l'Union "
                     "européenne (RGPD)",
        "laws_fadp": "la loi fédérale sur la protection des données (LPD)",
        "intro": "Cette politique explique comment {name} traite des données personnelles"
                 "{site}, et quels sont vos droits. Elle se fonde sur {laws}.",
        "intro_site": ", y compris sur le site web {website}",
        "audience": "Elle s'adresse à : {audience}.",
        "scope": "Elle couvre les activités énumérées au point 2. D'autres activités peuvent "
                 "faire l'objet d'une politique distincte.",
        "s_controller": "Qui est responsable de vos données",
        "controller_is": "Le responsable du traitement est :",
        "contact": "Contact : {contact}",
        "todo_address": "adresse postale",
        "todo_contact": "e-mail ou téléphone",
        "adviser": "Notre conseiller à la protection des données : {adviser}.",
        "eu_rep": "Notre représentant dans l'Union européenne : {rep}.",
        "s_purposes": "Quelles données nous traitons et pourquoi",
        "purposes_intro": "Nous traitons des données personnelles pour les finalités suivantes.",
        "todo_purposes": "les finalités, à partir des activités du registre",
        "purpose": "Finalité : {purpose}",
        "purpose_subs": " (notamment : {subs})",
        "todo_purpose": "finalité",
        "people": "Personnes concernées : {people}",
        "todo_people": "catégories de personnes",
        "data": "Données : {data}",
        "todo_data": "catégories de données",
        "sensitive": "Cela comprend des données sensibles : {items}.",
        "basis": "Base juridique (RGPD) : {basis}",
        "basis_interest": ", à savoir : {interest}",
        "todo_interest": "quel intérêt",
        "todo_basis": "base juridique",
        "s_sources": "D'où viennent les données",
        "sources_direct": "Nous collectons la plupart des données personnelles directement "
                          "auprès de vous, par exemple lorsque vous nous contactez, vous inscrivez "
                          "ou participez à nos activités.",
        "sources_other": "Nous recevons aussi des données d'autres sources : {sources}.",
        "todo_sources": "quelles sources",
        "s_recipients": "Qui reçoit les données",
        "recipients_intro": "Dans la limite des finalités ci-dessus, des données personnelles "
                            "peuvent être communiquées à :",
        "processors_intro": "Nous faisons appel à des prestataires qui traitent des données "
                            "pour notre compte et selon nos instructions (sous-traitants) :",
        "no_recipients": "Nous ne communiquons pas de données personnelles à des tiers, sauf si "
                         "la loi l'exige.",
        "s_abroad": "Communication de données à l'étranger",
        "abroad_intro": "Certaines données personnelles sont communiquées vers les États "
                        "suivants, ou peuvent y être consultées :",
        "adequate": "un État dont la législation assure un niveau de protection adéquat selon "
                    "le Conseil fédéral (OPDo, annexe 1)",
        "protected_by": "protection assurée par : {safeguards}",
        "todo_safeguard": "garantie (art. 16, al. 2, LPD) ou exception (art. 17 LPD)",
        "safeguard_copy": "Vous pouvez nous demander une copie des garanties à l'adresse de "
                          "contact indiquée ci-dessus.",
        "not_abroad": "Nous ne communiquons pas de données personnelles hors de Suisse.",
        "s_retention": "Combien de temps nous conservons les données",
        "retention_intro": "Nous conservons les données personnelles aussi longtemps que la "
                           "finalité l'exige ou que la loi nous y oblige. Ensuite, nous les "
                           "détruisons ou les anonymisons.",
        "todo_retention": "durée de conservation",
        "s_security": "Comment nous protégeons les données",
        "security_intro": "Nous protégeons les données personnelles par des mesures techniques "
                          "et organisationnelles adaptées au risque",
        "security_list": ", notamment :",
        "s_rights": "Vos droits",
        "rights_intro": "Vous avez le droit :",
        "rights": [
            "de demander si nous traitons des données vous concernant et d'en recevoir une "
            "copie (art. 25 LPD)",
            "de faire rectifier des données inexactes (art. 32, al. 1, LPD)",
            "de demander l'effacement de données, ou l'interdiction d'un traitement ou d'une "
            "communication à des tiers (art. 32, al. 2, LPD)",
            "de vous opposer à un traitement (art. 30, al. 2, let. b, LPD)",
            "de recevoir les données que vous nous avez communiquées dans un format électronique "
            "courant, ou de les faire transmettre à un autre responsable du traitement, lorsque "
            "les conditions sont remplies (art. 28 LPD)",
        ],
        "gdpr_rights_intro": "Lorsque le RGPD s'applique, vous avez aussi le droit :",
        "gdpr_rights": "d'accès (art. 15), de rectification (art. 16), d'effacement (art. 17), "
                       "à la limitation du traitement (art. 18), à la portabilité des données "
                       "(art. 20) et d'opposition (art. 21)",
        "gdpr_withdraw": "de retirer votre consentement à tout moment, sans que cela remette en "
                         "cause ce qui a été fait auparavant (art. 7, par. 3)",
        "gdpr_complaint": "d'introduire une réclamation auprès d'une autorité de contrôle, en "
                          "particulier dans l'État de l'UE ou de l'EEE où vous résidez ou "
                          "travaillez (art. 77)",
        "rights_contact": "Pour exercer vos droits, écrivez à {contact}. Nous pouvons vous "
                          "demander de prouver votre identité. Vous pouvez aussi dénoncer un "
                          "traitement au Préposé fédéral à la protection des données et à la "
                          "transparence (PFPDT, www.edoeb.admin.ch) (art. 49, al. 1, LPD).",
        "todo_request_contact": "contact pour les demandes",
        "s_automated": "Décisions individuelles automatisées",
        "automated_yes": "Nous prenons les décisions suivantes exclusivement sur la base d'un "
                         "traitement automatisé : {text}. Vous pouvez demander à faire valoir "
                         "votre point de vue et à ce que la décision soit revue par une personne "
                         "physique (art. 21, al. 2, LPD).",
        "todo_automated_text": "quelles décisions et leur logique",
        "automated_no": "Nous ne prenons pas de décision vous concernant exclusivement sur la "
                        "base d'un traitement automatisé.",
        "todo_automated": "si des décisions sont prises exclusivement de manière automatisée",
        "s_website": "Site web et cookies",
        "website": "Notre site web {website} utilise des cookies et des technologies "
                   "similaires. Notre politique en matière de cookies explique lesquels et "
                   "comment les refuser.",
        "s_law": "Droit applicable et for",
        "s_changes": "Entrée en vigueur et modifications",
        "changes": "Cette politique s'applique dès le {date}. Nous pouvons la modifier si nos "
                   "traitements changent ; la version publiée sur notre site web ou disponible "
                   "auprès de nous fait foi.",
        "c_s_what": "Que sont les cookies",
        "c_what": "{name} utilise des cookies et des technologies similaires sur le site web "
                  "{website}. Un cookie est un petit fichier qu'un site web enregistre sur votre "
                  "appareil. Les technologies similaires (pixels, stockage local, scripts "
                  "d'autres fournisseurs) fonctionnent de la même manière. Certains sont "
                  "essentiels au fonctionnement du site ; vous pouvez refuser les autres.",
        "todo_website": "adresse du site web",
        "c_s_used": "Cookies utilisés",
        "todo_cookies": "liste des cookies et outils utilisés sur le site",
        "c_kept": ". Durée de conservation : {duration}",
        "c_s_choice": "Votre choix",
        "c_essential": "Les cookies essentiels sont nécessaires au fonctionnement du site. Vous "
                       "ne pouvez les éviter qu'en renonçant à utiliser le site.",
        "c_opt_in": "Nous n'utilisons les autres cookies qu'après votre accord ; aucun choix "
                    "n'est fait à votre place. Vous pouvez retirer votre consentement à tout "
                    "moment{how}.",
        "c_opt_in_how": " {methods}",
        "c_opt_out": "Vous pouvez refuser les autres cookies à tout moment {methods}. Le site "
                     "fonctionne sans eux.",
        "todo_refuse": "comment refuser",
        "or": ", ou ",
        "c_s_abroad": "Fournisseurs à l'étranger",
        "c_abroad": "Certains cookies transmettent des données à des fournisseurs dans "
                    "d'autres États :",
        "c_abroad_more": "Notre politique de confidentialité indique comment ces "
                         "données sont protégées.",
        "c_s_contact": "Contact et modifications",
        "c_contact": "Questions sur les cookies : {contact}. Version du {date}.",
        "todo_email": "e-mail de contact",
        "footer": "Rédigé avec Castrum DPO le {date}. À vérifier et adapter avant publication.",
    },
}

# Choice-list labels as they appear in a notice. English uses the tool's own lists.
LABELS = {
    "en": {
        "subjects": rc.DATA_SUBJECTS, "categories": rc.DATA_CATEGORIES,
        "recipients": rc.RECIPIENTS, "security": rc.SECURITY_MEASURES,
        "sensitive": rc.SENSITIVE_CATEGORIES, "services": pr.SERVICE_TYPES,
        "legal_bases": {
            "consent": "your consent",
            "contract": "a contract with you, or steps you asked for before a contract",
            "legal_obligation": "a legal obligation we must meet",
            "vital_interests": "the protection of your vital interests or those of another "
                               "person",
            "public_task": "a task in the public interest",
            "legitimate_interests": "our legitimate interests",
        },
        "safeguards": {
            "treaty": "an international treaty (FADP art. 16 para. 2 let. a)",
            "contract_clauses": "contract clauses notified to the FDPIC (FADP art. 16 para. 2 "
                                "let. b)",
            "standard_clauses": "standard contractual clauses approved or recognised by the "
                                "FDPIC (FADP art. 16 para. 2 let. d)",
            "bcr": "binding corporate rules (FADP art. 16 para. 2 let. e)",
            "derogation": "a derogation of FADP art. 17, for example your explicit consent",
        },
        "cookie_categories": {
            "essential": "Essential (needed for the website to work)",
            "preferences": "Preferences (remember your choices)",
            "statistics": "Statistics (count visits and measure use)",
            "marketing": "Marketing (advertising, tracking across websites, social media)",
        },
        "refuse": {
            "banner": "the cookie banner shown on your first visit",
            "settings_link": "the link “Cookie settings” at the bottom of every page",
            "browser": "the settings of your browser (block or delete cookies)",
        },
    },
    "fr": {
        "subjects": {
            "members": "Membres", "committee": "Membres du comité", "volunteers": "Bénévoles",
            "donors": "Donateurs", "beneficiaries": "Bénéficiaires", "staff": "Personnel",
            "applicants": "Candidats à un emploi", "customers": "Clients",
            "prospects": "Prospects", "suppliers": "Fournisseurs et leurs contacts",
            "patients": "Patients", "users": "Utilisateurs d'un site web ou d'une application",
            "subscribers": "Abonnés à la newsletter", "minors": "Mineurs", "other": "Autres",
        },
        "categories": {
            "identity": "Identité, coordonnées, images",
            "personal_life": "Vie personnelle (situation familiale, habitudes)",
            "financial": "Informations économiques et financières (cotisations, dons, "
                         "coordonnées bancaires)",
            "connection": "Données de connexion (adresse IP, journaux)",
            "location": "Données de localisation",
            "avs": "Numéro AVS",
            "other": "Autres",
        },
        "recipients": {
            "internal": "Service interne qui traite les données",
            "processors": "Sous-traitants (prestataires)",
            "abroad": "Destinataires à l'étranger ou organisations internationales",
            "partners": "Partenaires institutionnels ou commerciaux",
            "other": "Autres",
        },
        "security": {
            "traceability": "Traçabilité (journalisation)",
            "software": "Protection des logiciels (mises à jour, antivirus)",
            "backup": "Sauvegardes", "encryption": "Chiffrement",
            "access_control": "Contrôle des accès des utilisateurs",
            "processor_control": "Contrôle des sous-traitants", "other": "Autres mesures",
        },
        "sensitive": {
            "beliefs": "opinions ou activités religieuses, philosophiques, politiques ou "
                       "syndicales",
            "health": "santé, sphère intime, origine raciale ou ethnique",
            "genetic": "données génétiques",
            "biometric": "données biométriques identifiant une personne de manière univoque",
            "prosecution": "poursuites ou sanctions pénales et administratives",
            "social_aid": "mesures d'aide sociale",
        },
        "services": {
            "cloud_storage": "stockage et partage de fichiers en ligne",
            "hosting": "hébergement d'un site web ou d'une application",
            "email": "messagerie et bureautique",
            "newsletter": "newsletter et envois",
            "accounting": "comptabilité, salaires ou fiduciaire",
            "members": "logiciel de gestion des membres, donateurs ou clients",
            "it_support": "support et maintenance informatique",
            "payment": "paiement et dons en ligne",
            "forms": "formulaires et sondages en ligne",
            "archiving": "archivage ou destruction de documents",
            "other": "autre service",
        },
        "legal_bases": {
            "consent": "votre consentement",
            "contract": "un contrat avec vous, ou des mesures précontractuelles prises à votre "
                        "demande",
            "legal_obligation": "une obligation légale à laquelle nous sommes soumis",
            "vital_interests": "la sauvegarde de vos intérêts vitaux ou de ceux d'une autre "
                               "personne",
            "public_task": "une mission d'intérêt public",
            "legitimate_interests": "nos intérêts légitimes",
        },
        "safeguards": {
            "treaty": "un traité international (art. 16, al. 2, let. a, LPD)",
            "contract_clauses": "des clauses contractuelles communiquées au PFPDT (art. 16, "
                                "al. 2, let. b, LPD)",
            "standard_clauses": "des clauses types de protection des données approuvées, "
                                "établies ou reconnues par le PFPDT (art. 16, al. 2, let. d, "
                                "LPD)",
            "bcr": "des règles d'entreprise contraignantes (art. 16, al. 2, let. e, LPD)",
            "derogation": "une exception de l'art. 17 LPD, par exemple votre consentement exprès",
        },
        "cookie_categories": {
            "essential": "Essentiels (nécessaires au fonctionnement du site)",
            "preferences": "Préférences (mémoriser vos choix)",
            "statistics": "Statistiques (compter les visites et mesurer l'utilisation)",
            "marketing": "Marketing (publicité, suivi entre sites, réseaux sociaux)",
        },
        "refuse": {
            "banner": "via la bannière cookies affichée lors de votre première visite",
            "settings_link": "via le lien « Paramètres des cookies » en bas de chaque page",
            "browser": "via les réglages de votre navigateur (bloquer ou supprimer les cookies)",
        },
    },
}


# Frequent countries outside OPDo annex 1 (annex 1 countries come from rc.COUNTRY_ALIASES).
_FRENCH_COUNTRIES = {"switzerland": "Suisse", "india": "Inde", "china": "Chine",
                     "brazil": "Brésil", "singapore": "Singapour", "australia": "Australie",
                     "russia": "Russie", "ukraine": "Ukraine", "turkey": "Turquie",
                     "türkiye": "Turquie", "philippines": "Philippines", "south africa":
                     "Afrique du Sud", "mexico": "Mexique", "morocco": "Maroc"}


def country_name(country: str, lang: str) -> str:
    """Country as written in the notice: French names in French notices, when known."""
    if lang != "fr":
        return country
    key = (country or "").strip().casefold()
    return rc.COUNTRY_ALIASES.get(key) or _FRENCH_COUNTRIES.get(key) or country


def of_name(name: str, lang: str) -> str:
    """"of Asso Lac" / "de l'Asso" style: French elides "de" before a vowel or a mute h."""
    if lang == "fr":
        return ("d'" if name[:1].casefold() in "aàâeéèêiîoôuûyh" else "de ") + name
    return name
