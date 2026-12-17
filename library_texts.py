"""Fixed texts of the document templates of the Document library.

Four internal documents can be drafted from a template: processing regulation, internal data
protection policy, breach procedure and confidentiality undertaking. Every sentence is written
here and reviewed by a person; the tool only fills in the organisation's own data (name,
address, contacts, RoPA activities, processors). No AI. Text in [square brackets] is for the
organisation to complete in Word before it uploads the final version for approval.
English and French; the French wording must be proofread by a professional before the pilot.

Legal references in the texts (verified on Fedlex and EUR-Lex): OPDo art. 4 and art. 5
para. 1 to 3; OPDo art. 15 para. 4; FADP art. 6, art. 8 para. 1, art. 9 para. 1, art. 24
para. 1 and 4, art. 25; GDPR art. 5, art. 24 para. 2, art. 33 para. 1.
"""

COMMON = {
    "en": {
        "draft_mark": "DRAFT from Castrum DPO - complete the parts in [brackets], then upload "
                      "the final version for approval",
        "org_line": "Organisation: {org}",
        "address_line": "Address: {address}",
        "version_line": "Version: [1.0]    Date: {date}",
        "approval": "Approval",
        "approved_by": "Approved by: [name, function]",
        "approved_on": "Date: [date]",
        "signature": "Signature: ______________________",
        "none_recorded": "[None recorded yet in Castrum DPO: complete this list]",
        "sensitive_mark": "{name} (sensitive data)",
        "unknown": "[to complete]",
    },
    "fr": {
        "draft_mark": "PROJET issu de Castrum DPO - complétez les parties entre [crochets], puis "
                      "téléversez la version finale pour approbation",
        "org_line": "Organisation : {org}",
        "address_line": "Adresse : {address}",
        "version_line": "Version : [1.0]    Date : {date}",
        "approval": "Approbation",
        "approved_by": "Approuvé par : [nom, fonction]",
        "approved_on": "Date : [date]",
        "signature": "Signature : ______________________",
        "none_recorded": "[Rien n'est encore saisi dans Castrum DPO : complétez cette liste]",
        "sensitive_mark": "{name} (données sensibles)",
        "unknown": "[à compléter]",
    },
}

# Each template: title and sections. A section has a title, paragraphs and, optionally, a list
# ("items") or a list filled from the organisation's data ("list": "activities",
# "sensitive_activities" or "processors").
TEMPLATES = {
    "en": {
        "processing_regulation": {
            "title": "Processing regulation",
            "sections": [
                {"title": "1. Purpose and scope",
                 "paragraphs": [
                     "This regulation describes how {org} processes personal data by automated "
                     "means where it processes sensitive personal data on a large scale or "
                     "carries out high-risk profiling (OPDo art. 5 para. 1). It applies to "
                     "everyone who works with these data for {org}, staff and volunteers."]},
                {"title": "2. Internal organisation",
                 "paragraphs": ["Responsible for data protection: {responsible}.",
                                "Data protection adviser: {adviser}."],
                 "items": ["[Name or function] decides why and how the data are processed.",
                           "[Name or function] manages the IT systems and the access rights.",
                           "[Name or function] answers requests from data subjects.",
                           "[Name or function] handles data breaches."]},
                {"title": "3. Processing covered by this regulation",
                 "paragraphs": ["The following activities of the record of processing "
                                "activities process sensitive personal data:"],
                 "list": "sensitive_activities"},
                {"title": "4. How the data are processed",
                 "items": [
                     "Data are collected only for the purposes recorded for each activity and "
                     "only as far as needed.",
                     "Each person sees only the data needed for their task. Access rights are "
                     "given by [function] and removed when the task ends.",
                     "Data are kept only as long as recorded for each activity, then deleted "
                     "or anonymised by [function].",
                     "Service providers process data only under a contract (FADP art. 9 "
                     "para. 1). Current providers are listed below."],
                 "list": "processors"},
                {"title": "5. Control procedures",
                 "items": [
                     "Access to the sensitive data is logged; the logs are kept for at least "
                     "one year, separately from the system (OPDo art. 4).",
                     "[Function] reviews the access rights every [6] months.",
                     "[Function] checks once a year that this regulation is followed."]},
                {"title": "6. Data security measures",
                 "paragraphs": [
                     "The technical and organisational measures are recorded in the Security "
                     "page of Castrum DPO and listed in the compliance report. [Add any measure "
                     "specific to the processing above.]"]},
                {"title": "7. Updates",
                 "paragraphs": [
                     "This regulation is updated regularly, at least every [12] months and "
                     "after every important change, and given to the data protection adviser "
                     "(OPDo art. 5 para. 3)."]},
            ]},
        "dp_policy": {
            "title": "Internal data protection policy",
            "sections": [
                {"title": "1. Why this policy",
                 "paragraphs": [
                     "{org} handles personal data of members, donors, volunteers, staff and the "
                     "people it helps. This policy sets the rules everyone at {org} follows "
                     "(GDPR art. 24 para. 2)."]},
                {"title": "2. Our principles",
                 "items": [
                     "We process personal data lawfully, in good faith and in a way people can "
                     "expect (FADP art. 6; GDPR art. 5).",
                     "We collect only the data we need, for purposes we have stated.",
                     "We keep data correct and delete them when they are no longer needed.",
                     "We protect data against loss, theft and access by the wrong people "
                     "(FADP art. 8 para. 1)."]},
                {"title": "3. Who is responsible",
                 "paragraphs": ["Responsible for data protection: {responsible}.",
                                "Data protection adviser: {adviser}.",
                                "Contact for questions: {contact}."]},
                {"title": "4. Rules for everyone",
                 "items": [
                     "Use only the organisation's tools and accounts for personal data, not "
                     "private e-mail or private chat apps.",
                     "Share data only with people who need them for their task.",
                     "Lock your screen and keep paper files locked away.",
                     "Do not send lists of people to outside services without asking "
                     "{responsible}.",
                     "Report at once any loss, theft or mistake with personal data to "
                     "{contact}."]},
                {"title": "5. Our activities and service providers",
                 "paragraphs": ["Our processing activities are recorded in the record of "
                                "processing activities:"],
                 "list": "activities"},
                {"title": "6. Requests from people",
                 "paragraphs": [
                     "Anyone may ask which data we hold about them (FADP art. 25). Forward "
                     "every such request the same day to {contact}; do not answer it "
                     "yourself."]},
                {"title": "7. Training and review",
                 "paragraphs": [
                     "Everyone who works with personal data takes a short training once a "
                     "year. {responsible} reviews this policy every [12] months."]},
            ]},
        "breach_procedure": {
            "title": "Breach procedure",
            "sections": [
                {"title": "1. What is a data breach",
                 "paragraphs": [
                     "A breach is any event where personal data are lost, destroyed, changed, "
                     "disclosed or accessed without permission: a stolen laptop, an e-mail to "
                     "the wrong person, a hacked account, a lost paper file."]},
                {"title": "2. Report at once",
                 "paragraphs": [
                     "Anyone who notices or suspects a breach tells {contact} at once, also "
                     "outside office hours: [phone number]. Use the report form of Castrum DPO "
                     "if you can. Do not delete anything."]},
                {"title": "3. First steps (within hours)",
                 "items": ["Stop the breach: change passwords, block accounts, recall the "
                           "e-mail.",
                           "Write down what happened, when, which data and how many people.",
                           "[Function] records the incident in Castrum DPO (Incidents)."]},
                {"title": "4. Who decides and who informs",
                 "items": [
                     "[Name or function] decides, with the data protection adviser "
                     "({adviser}), whether the FDPIC must be told.",
                     "The FDPIC is told as soon as possible if the breach is likely to lead to "
                     "a high risk for the people concerned (FADP art. 24 para. 1).",
                     "If the GDPR applies, the competent EU authority is told within 72 hours "
                     "unless the breach is unlikely to result in a risk (GDPR art. 33 "
                     "para. 1).",
                     "The people concerned are informed when it is needed for their "
                     "protection or the FDPIC asks for it (FADP art. 24 para. 4).",
                     "[Name or function] writes and sends the notices."]},
                {"title": "5. Documentation",
                 "paragraphs": [
                     "Every breach is documented in Castrum DPO, even when nobody needs to be "
                     "told: what happened, the effects and the measures taken. The "
                     "documentation is kept for at least two years (OPDo art. 15 para. 4)."]},
                {"title": "6. Learn",
                 "paragraphs": ["After each breach, [function] checks what must change so it "
                                "does not happen again."]},
            ]},
        "confidentiality": {
            "title": "Confidentiality undertaking",
            "sections": [
                {"title": "Person signing",
                 "paragraphs": ["Name: [first name and last name]",
                                "Role at {org}: [staff / volunteer / board member]"]},
                {"title": "Undertaking",
                 "paragraphs": ["In my work for {org} I see personal data of other people. "
                                "I undertake to:"],
                 "items": [
                     "keep these data confidential and not tell anyone outside {org};",
                     "use the data only for my tasks at {org}, as I am instructed;",
                     "not copy data to private devices, private accounts or private chat "
                     "apps;",
                     "tell {contact} at once if data are lost, stolen or sent to the wrong "
                     "person;",
                     "give back or delete all data when my work for {org} ends."]},
                {"title": "Duration",
                 "paragraphs": ["This undertaking continues after my work for {org} ends."]},
            ]},
    },
    "fr": {
        "processing_regulation": {
            "title": "Règlement de traitement",
            "sections": [
                {"title": "1. But et champ d'application",
                 "paragraphs": [
                     "Ce règlement décrit comment {org} traite des données personnelles de "
                     "manière automatisée lorsqu'elle traite des données personnelles "
                     "sensibles en grande quantité ou effectue un profilage à risque élevé "
                     "(art. 5, al. 1, OPDo). Il s'applique à toutes les personnes qui "
                     "travaillent avec ces données pour {org}, personnel et bénévoles."]},
                {"title": "2. Organisation interne",
                 "paragraphs": ["Responsable de la protection des données : {responsible}.",
                                "Conseiller à la protection des données : {adviser}."],
                 "items": ["[Nom ou fonction] décide pourquoi et comment les données sont "
                           "traitées.",
                           "[Nom ou fonction] gère les systèmes informatiques et les droits "
                           "d'accès.",
                           "[Nom ou fonction] répond aux demandes des personnes concernées.",
                           "[Nom ou fonction] gère les violations de la sécurité des "
                           "données."]},
                {"title": "3. Traitements couverts par ce règlement",
                 "paragraphs": ["Les activités suivantes du registre des activités de "
                                "traitement portent sur des données personnelles sensibles :"],
                 "list": "sensitive_activities"},
                {"title": "4. Procédures de traitement",
                 "items": [
                     "Les données sont collectées uniquement pour les finalités inscrites pour "
                     "chaque activité et seulement dans la mesure nécessaire.",
                     "Chaque personne ne voit que les données nécessaires à sa tâche. Les "
                     "droits d'accès sont attribués par [fonction] et retirés à la fin de la "
                     "tâche.",
                     "Les données sont conservées uniquement pendant la durée inscrite pour "
                     "chaque activité, puis effacées ou anonymisées par [fonction].",
                     "Les prestataires traitent des données uniquement sur la base d'un "
                     "contrat (art. 9, al. 1, LPD). Les prestataires actuels sont indiqués "
                     "ci-dessous."],
                 "list": "processors"},
                {"title": "5. Procédures de contrôle",
                 "items": [
                     "Les accès aux données sensibles sont journalisés ; les journaux sont "
                     "conservés au moins un an, séparément du système (art. 4 OPDo).",
                     "[Fonction] contrôle les droits d'accès tous les [6] mois.",
                     "[Fonction] vérifie une fois par an que ce règlement est respecté."]},
                {"title": "6. Mesures de sécurité des données",
                 "paragraphs": [
                     "Les mesures techniques et organisationnelles sont saisies dans la page "
                     "Sécurité de Castrum DPO et figurent dans le rapport de conformité. "
                     "[Ajoutez toute mesure propre aux traitements ci-dessus.]"]},
                {"title": "7. Mises à jour",
                 "paragraphs": [
                     "Ce règlement est mis à jour régulièrement, au moins tous les [12] mois "
                     "et après chaque changement important, et remis au conseiller à la "
                     "protection des données (art. 5, al. 3, OPDo)."]},
            ]},
        "dp_policy": {
            "title": "Politique interne de protection des données",
            "sections": [
                {"title": "1. Pourquoi cette politique",
                 "paragraphs": [
                     "{org} traite des données personnelles de membres, donateurs, bénévoles, "
                     "collaborateurs et des personnes qu'elle aide. Cette politique fixe les "
                     "règles que chacun suit chez {org} (art. 24, par. 2, RGPD)."]},
                {"title": "2. Nos principes",
                 "items": [
                     "Nous traitons les données personnelles de manière licite, de bonne foi et "
                     "de façon reconnaissable pour les personnes (art. 6 LPD ; art. 5 RGPD).",
                     "Nous collectons seulement les données nécessaires, pour des finalités "
                     "annoncées.",
                     "Nous gardons les données exactes et les effaçons lorsqu'elles ne sont "
                     "plus nécessaires.",
                     "Nous protégeons les données contre la perte, le vol et l'accès par des "
                     "personnes non autorisées (art. 8, al. 1, LPD)."]},
                {"title": "3. Responsabilités",
                 "paragraphs": ["Responsable de la protection des données : {responsible}.",
                                "Conseiller à la protection des données : {adviser}.",
                                "Contact pour les questions : {contact}."]},
                {"title": "4. Règles pour tous",
                 "items": [
                     "Utilisez seulement les outils et comptes de l'organisation pour les "
                     "données personnelles, pas une messagerie ou un chat privés.",
                     "Ne partagez des données qu'avec les personnes qui en ont besoin pour "
                     "leur tâche.",
                     "Verrouillez votre écran et gardez les dossiers papier sous clé.",
                     "N'envoyez pas de listes de personnes à des services externes sans "
                     "demander à {responsible}.",
                     "Signalez immédiatement toute perte, tout vol ou toute erreur concernant "
                     "des données personnelles à {contact}."]},
                {"title": "5. Nos activités et prestataires",
                 "paragraphs": ["Nos activités de traitement figurent dans le registre des "
                                "activités de traitement :"],
                 "list": "activities"},
                {"title": "6. Demandes des personnes",
                 "paragraphs": [
                     "Toute personne peut demander quelles données nous détenons sur elle "
                     "(art. 25 LPD). Transmettez chaque demande le jour même à {contact} ; n'y "
                     "répondez pas vous-même."]},
                {"title": "7. Formation et révision",
                 "paragraphs": [
                     "Toute personne qui travaille avec des données personnelles suit une "
                     "courte formation chaque année. {responsible} révise cette politique tous "
                     "les [12] mois."]},
            ]},
        "breach_procedure": {
            "title": "Procédure en cas de violation de la sécurité des données",
            "sections": [
                {"title": "1. Qu'est-ce qu'une violation de la sécurité des données",
                 "paragraphs": [
                     "C'est tout événement par lequel des données personnelles sont perdues, "
                     "détruites, modifiées, divulguées ou consultées sans autorisation : un "
                     "ordinateur volé, un e-mail envoyé à la mauvaise personne, un compte "
                     "piraté, un dossier papier perdu."]},
                {"title": "2. Signaler immédiatement",
                 "paragraphs": [
                     "Toute personne qui constate ou soupçonne une violation prévient "
                     "immédiatement {contact}, aussi en dehors des heures de bureau : [numéro "
                     "de téléphone]. Utilisez si possible le formulaire de signalement de "
                     "Castrum DPO. N'effacez rien."]},
                {"title": "3. Premières mesures (dans les heures)",
                 "items": ["Arrêter la violation : changer les mots de passe, bloquer les "
                           "comptes, rappeler l'e-mail.",
                           "Noter ce qui s'est passé, quand, quelles données et combien de "
                           "personnes.",
                           "[Fonction] saisit l'incident dans Castrum DPO (Incidents)."]},
                {"title": "4. Qui décide et qui informe",
                 "items": [
                     "[Nom ou fonction] décide, avec le conseiller à la protection des données "
                     "({adviser}), s'il faut annoncer la violation au PFPDT.",
                     "Le PFPDT est informé dans les meilleurs délais si la violation entraîne "
                     "vraisemblablement un risque élevé pour les personnes concernées "
                     "(art. 24, al. 1, LPD).",
                     "Si le RGPD s'applique, l'autorité européenne compétente est informée "
                     "dans les 72 heures, sauf si un risque est peu probable (art. 33, par. 1, "
                     "RGPD).",
                     "Les personnes concernées sont informées lorsque leur protection l'exige "
                     "ou que le PFPDT le demande (art. 24, al. 4, LPD).",
                     "[Nom ou fonction] rédige et envoie les annonces."]},
                {"title": "5. Documentation",
                 "paragraphs": [
                     "Chaque violation est documentée dans Castrum DPO, même si personne ne "
                     "doit être informé : les faits, leurs effets et les mesures prises. La "
                     "documentation est conservée au moins deux ans (art. 15, al. 4, OPDo)."]},
                {"title": "6. Tirer les leçons",
                 "paragraphs": ["Après chaque violation, [fonction] vérifie ce qui doit changer "
                                "pour qu'elle ne se reproduise pas."]},
            ]},
        "confidentiality": {
            "title": "Engagement de confidentialité",
            "sections": [
                {"title": "Personne qui signe",
                 "paragraphs": ["Nom : [prénom et nom]",
                                "Rôle chez {org} : [collaborateur / bénévole / membre du "
                                "comité]"]},
                {"title": "Engagement",
                 "paragraphs": ["Dans mon activité pour {org}, je vois des données "
                                "personnelles d'autres personnes. Je m'engage à :"],
                 "items": [
                     "garder ces données confidentielles et ne les communiquer à personne en "
                     "dehors de {org} ;",
                     "utiliser les données uniquement pour mes tâches chez {org}, selon les "
                     "instructions reçues ;",
                     "ne pas copier de données sur des appareils, comptes ou chats privés ;",
                     "prévenir immédiatement {contact} si des données sont perdues, volées ou "
                     "envoyées à la mauvaise personne ;",
                     "rendre ou effacer toutes les données à la fin de mon activité pour "
                     "{org}."]},
                {"title": "Durée",
                 "paragraphs": ["Cet engagement continue après la fin de mon activité pour "
                                "{org}."]},
            ]},
    },
}
