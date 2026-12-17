"""Castrum DPO, security measures: the catalogue of technical and organisational measures.

Plain data, no Streamlit and no database. Each measure is one yes/no question that a person
without IT knowledge can answer, with a short reason ("why"), cheap practical tips ("how"),
the security goals it serves and its legal reference.

Legal basis, read on Fedlex on 12 December 2026 (OPDo, SR 235.11, state 1 December 2025):
- FADP art. 8 para. 1 to 3: appropriate technical and organisational measures; minimum
  requirements set by the Federal Council.
- OPDo art. 1: protection need, risk, state of the art and cost; para. 5: reassess while the
  processing lasts.
- OPDo art. 2 let. a to d: confidentiality, availability, integrity, traceability.
- OPDo art. 3 para. 1 to 3: the list of controls the areas below follow.
- OPDo art. 4 para. 1, 4 and 5 (wording of 1 December 2025): logging for sensitive data on a
  large scale or high-risk profiling when prevention is not enough; logs kept at least one
  year, separately.
- OPDo art. 5 para. 1 to 3: processing regulation for the same cases.
- FADP art. 9 para. 2: the controller makes sure a processor can guarantee security.
- FADP art. 7: data protection by design and by default (G6).
- GDPR art. 32 para. 1 let. a to d: shown in addition when the GDPR applies.

Measures and tips were compared on 12 December 2026 with the FDPIC guide on technical and
organisational measures (TOM, 15 January 2024, chapters 2 to 8), course Module 6 and the Clusif
incident guide (2011, chapter 5).
"""
from dataclasses import dataclass
from i18n import N_

VERSION = "security-2026-12-12b"

# Levels: how important a measure is for this organisation (the rules may raise a level).
ESSENTIAL, SENSITIVE, BY_LAW, RECOMMENDED = "essential", "sensitive", "by_law", "recommended"
LEVELS = {ESSENTIAL: N_("Essential"), SENSITIVE: N_("Essential with sensitive data"),
          BY_LAW: N_("Required by law in some cases"), RECOMMENDED: N_("Recommended")}

# Security goals, OPDo art. 2 let. a to d
GOALS = {"C": N_("Confidentiality"), "A": N_("Availability"), "I": N_("Integrity"), "T": N_("Traceability")}

AREAS = {
    "A": N_("Who can see what"),
    "B": N_("Devices and premises"),
    "C": N_("Keeping systems healthy"),
    "D": N_("Backups and recovery"),
    "E": N_("Sending and sharing"),
    "F": N_("Traceability and detection"),
    "G": N_("People and rules"),
}
# Short names used in the privacy notice ("How we protect the data"): areas only, never
# details or weaknesses.
AREA_NOTICE = {
    "en": {"A": "access control", "B": "protection of devices and premises",
           "C": "up-to-date and protected systems", "D": "backups",
           "E": "secure transmission", "F": "traceability and breach detection",
           "G": "confidentiality undertakings and staff training"},
    "fr": {"A": "contrôle des accès", "B": "protection des appareils et des locaux",
           "C": "systèmes à jour et protégés", "D": "sauvegardes",
           "E": "transmission sécurisée", "F": "traçabilité et détection des violations",
           "G": "engagements de confidentialité et formation du personnel"},
}


@dataclass(frozen=True)
class Measure:
    key: str
    area: str
    question: str
    why: str
    how: tuple
    level: str
    goals: str
    ref: str
    gdpr_ref: str = "GDPR art. 32 para. 1 let. b"
    computed: bool = False  # answered by another module, not in Security


MEASURES = [
    # A. Who can see what (OPDo art. 3 para. 1)
    Measure("A1", "A", N_("Does each person have their own login (no shared accounts)?"),
            N_("With shared accounts nobody can tell who did what, and you cannot remove one "
            "person's access."),
            (N_("Create one account per person in e-mail and cloud tools."),
             N_("Replace shared passwords such as \"office@\" with personal accounts and a "
             "shared mailbox.")),
            ESSENTIAL, N_("CT"), N_("OPDo art. 3 para. 1 let. a")),
    Measure("A2", "A", N_("Can people see only the data they need for their task?"),
            N_("The fewer people see a file, the smaller the damage if an account is misused."),
            (N_("Use folders with permissions per team (for example committee, accounting)."),
             N_("Check once a year who has access to what.")),
            ESSENTIAL, "C", N_("OPDo art. 3 para. 1 let. a")),
    Measure("A3", "A", N_("Are accesses removed the day someone leaves (staff, volunteers)?"),
            N_("Old accounts of people who left are a common way in for attackers."),
            (N_("Keep a short leaver checklist: e-mail, cloud, keys, group chats."),
             N_("Name one person who removes the accesses.")),
            ESSENTIAL, "C", N_("OPDo art. 3 para. 1 let. a")),
    Measure("A4", "A", N_("Is two-step login turned on for e-mail and cloud tools?"),
            N_("A stolen password alone is then not enough to get in."),
            (N_("Turn on two-step login (code on the phone or an app) in each tool."),
             N_("Start with e-mail and the tool that holds the most personal data.")),
            ESSENTIAL, "C", N_("OPDo art. 3 para. 1 let. c")),
    Measure("A5", "A", N_("Do people use strong passwords or a password manager?"),
            N_("Short or reused passwords are guessed or leaked first."),
            (N_("Use a password manager; long passphrases are easier to remember."),
             N_("Never reuse a work password for private sites.")),
            ESSENTIAL, "C", N_("OPDo art. 3 para. 1 let. c")),
    Measure("A6", "A", N_("Is access to sensitive files limited to a named group of people?"),
            N_("Health, social help or belief data can harm people badly if it leaks."),
            (N_("Keep sensitive files in a separate folder with its own permissions."),
             N_("Write down who is in the group and why.")),
            SENSITIVE, "C", N_("OPDo art. 3 para. 1 let. a")),
    Measure("A7", "A", N_("Is working from home secured (two-step login, firewall on home "
            "computers)?"),
            N_("Staff and volunteers often work from home, on networks and devices you do not "
            "control."),
            (N_("Use two-step login for every remote access to e-mail, cloud and shared folders."),
             N_("Keep the firewall and updates on for home computers that hold work data.")),
            RECOMMENDED, "C", N_("OPDo art. 3 para. 1 let. c")),
    # B. Devices and premises (OPDo art. 3 para. 1 let. b and c, para. 2 let. a)
    Measure("B1", "B", N_("Are offices and filing cabinets with personal data locked?"),
            N_("Paper files and computers are personal data too."),
            (N_("Lock the office and the cabinets with member or client files."),
             N_("Do not leave files on desks overnight."),
             N_("Accompany visitors; consider an alarm for rooms with sensitive files.")),
            ESSENTIAL, "C", N_("OPDo art. 3 para. 1 let. b")),
    Measure("B2", "B", N_("Do computers and phones lock automatically after a few minutes?"),
            N_("An unlocked device can be used by anyone passing by."),
            (N_("Set screen lock to 5 minutes or less with a PIN or password."),
             N_("Turn screens away from the door and collect printouts at once.")),
            ESSENTIAL, "C", N_("OPDo art. 3 para. 1 let. c")),
    Measure("B3", "B", N_("Are laptops and phones encrypted?"),
            N_("If a device is lost or stolen, encrypted data cannot be read. This can also spare "
            "you from informing people after a loss."),
            (N_("Turn on FileVault (Mac) or BitLocker (Windows); phones with a PIN are usually "
             "encrypted."),
             N_("Encrypt USB sticks with sensitive data, or do not use them."),
             N_("Keep recovery keys safe and known to few people.")),
            SENSITIVE, "C", N_("OPDo art. 3 para. 2 let. a"), N_("GDPR art. 32 para. 1 let. a")),
    Measure("B4", "B", N_("Are USB sticks and private devices controlled?"),
            N_("Data on private devices or sticks is easily lost and hard to delete later."),
            (N_("Agree simple rules: which private devices may hold work data, and how."),
             N_("Lock away USB sticks with sensitive data and do not plug in unknown sticks.")),
            RECOMMENDED, N_("CI"), N_("OPDo art. 3 para. 2 let. a")),
    Measure("B5", "B", N_("Are old paper and devices destroyed safely (shredder, wipe)?"),
            N_("Thrown-away paper and old computers still contain personal data."),
            (N_("Shred paper with personal data; wipe or destroy old disks and phones."),),
            ESSENTIAL, "C", N_("OPDo art. 3 para. 2 let. a")),
    Measure("B6", "B", N_("Do you keep a list of devices and who has them?"),
            N_("Without a list you cannot check what was lost or get devices back when someone "
            "leaves."),
            (N_("Keep a simple table: device, who uses it, whether it is encrypted."),),
            RECOMMENDED, N_("CA"), N_("OPDo art. 3 para. 2 let. a")),
    # C. Keeping systems healthy (OPDo art. 3 para. 1 let. c, para. 2 let. e and f)
    Measure("C1", "C", N_("Are updates installed automatically on all devices?"),
            N_("Most attacks use known flaws that an update would have closed."),
            (N_("Turn on automatic updates for the system, the browser and office software."),),
            ESSENTIAL, N_("IA"), N_("OPDo art. 3 para. 2 let. f")),
    Measure("C2", "C", N_("Is antivirus or the built-in protection active?"),
            N_("It stops a large part of common malware."),
            (N_("The built-in protection of Windows and macOS is enough for most small teams."),
             N_("Turn on the spam and phishing filter of your mail service.")),
            ESSENTIAL, N_("IA"), N_("OPDo art. 3 para. 2 let. f")),
    Measure("C3", "C", N_("Is the Wi-Fi protected and are guests on a separate network?"),
            N_("Visitors on your network could reach shared folders and printers."),
            (N_("Use a strong Wi-Fi password and a guest network for visitors."),),
            RECOMMENDED, "C", N_("OPDo art. 3 para. 1 let. c")),
    Measure("C4", "C", N_("Do you use only software that still gets security updates?"),
            N_("Old systems (for example Windows 7) no longer get fixes."),
            (N_("List your devices once and replace those without updates."),),
            RECOMMENDED, "I", N_("OPDo art. 3 para. 2 let. f")),
    Measure("C5", "C", N_("Do only one or two people have administrator rights?"),
            N_("Malware and mistakes do much more harm with administrator rights."),
            (N_("Use a normal account for daily work and a separate administrator account only "
             "when needed."),),
            RECOMMENDED, N_("CI"), N_("OPDo art. 3 para. 1 let. c")),
    # D. Backups and recovery (OPDo art. 3 para. 2 let. d)
    Measure("D1", "D", N_("Is important data backed up automatically?"),
            N_("Without a backup, a broken disk or ransomware can wipe out your files."),
            (N_("Use the backup of your cloud tool or an automatic backup to a disk."),
             N_("Protect backups like the originals (password, encryption) and tell staff how "
             "backups work.")),
            ESSENTIAL, "A", N_("OPDo art. 3 para. 2 let. d"), N_("GDPR art. 32 para. 1 let. c")),
    Measure("D2", "D", N_("Is one copy kept separately (offline or in another place)?"),
            N_("Ransomware also encrypts backups it can reach."),
            (N_("Keep one backup disk unplugged, or a copy with a separate account."),),
            ESSENTIAL, "A", N_("OPDo art. 3 para. 2 let. d"), N_("GDPR art. 32 para. 1 let. c")),
    Measure("D3", "D", N_("Have you tested restoring a backup in the last 12 months?"),
            N_("Many backups fail exactly when they are needed."),
            (N_("Once a year, restore one folder and check that it opens."),),
            RECOMMENDED, "A", N_("OPDo art. 3 para. 2 let. d"), N_("GDPR art. 32 para. 1 let. c and d")),
    # E. Sending and sharing (OPDo art. 3 para. 2 let. c, para. 3 let. b)
    Measure("E1", "E", N_("Is sensitive data sent only encrypted (secure link, encrypted e-mail)?"),
            N_("Normal e-mail can be read on the way and is easily sent to the wrong person."),
            (N_("Send a secure link with a password given by phone or SMS instead of an "
             "attachment."),
             N_("Give the password by another channel and keep it known to few people.")),
            SENSITIVE, "C", N_("OPDo art. 3 para. 2 let. c"), N_("GDPR art. 32 para. 1 let. a")),
    Measure("E2", "E", N_("Do shared links have an expiry date or named recipients?"),
            N_("Links \"for anyone with the link\" stay open for ever."),
            (N_("Share with named people, or set an expiry date on links."),),
            RECOMMENDED, "C", N_("OPDo art. 3 para. 2 let. c")),
    Measure("E3", "E", N_("Is work data kept out of private accounts and private chat apps?"),
            N_("In private accounts you cannot control, find or delete the data."),
            (N_("Use the organisation's tools for member and client data, not private e-mail or "
             "private chat groups."),),
            ESSENTIAL, N_("CT"), N_("OPDo art. 3 para. 3 let. b")),
    # F. Traceability and detection (OPDo art. 3 para. 3, art. 4)
    Measure("F1", "F", N_("Can you see who changed which data and when (history, logs)?"),
            N_("It helps to find mistakes and to understand a breach."),
            (N_("Use tools that keep a history of changes and keep it turned on."),),
            RECOMMENDED, "T", N_("OPDo art. 3 para. 3 let. a")),
    Measure("F2", "F", N_("Do staff and volunteers know how to report a suspected breach?"),
            N_("Deadlines run from the moment you know: a quick report matters."),
            (N_("Share the report form of the Incidents tab and tell people to use it at once."),),
            ESSENTIAL, "T", N_("OPDo art. 3 para. 3 let. c")),
    Measure("F3", "F", N_("Is there a breach procedure with named people?"),
            N_("In a breach you must decide fast who informs the FDPIC and the people concerned."),
            (N_("Name who decides and who writes the notices; the Incidents tab guides the "
             "steps."),),
            ESSENTIAL, "T", N_("OPDo art. 3 para. 3 let. c"), N_("GDPR art. 32 para. 1 let. d")),
    Measure("F4", "F", N_("Is access to sensitive data logged, with logs kept at least one year "
            "and separately?"),
            N_("Required for sensitive data on a large scale or high-risk profiling when "
            "prevention alone is not enough."),
            (N_("Turn on access logs in the tool that holds the sensitive data."),
             N_("Keep the logs for at least one year, apart from the tool itself, readable only "
             "by the people who check them.")),
            BY_LAW, "T", N_("OPDo art. 4 para. 1, 4 and 5")),
    # G. People and rules (FADP art. 7, 8 and 9)
    Measure("G1", "G", N_("Have staff and volunteers signed a confidentiality undertaking?"),
            N_("People must know that what they see stays inside the organisation."),
            (N_("Add one paragraph to the work contract or the volunteer agreement."),),
            ESSENTIAL, "C", N_("FADP art. 8 para. 1"), N_("GDPR art. 32 para. 4")),
    Measure("G2", "G", N_("Do people get short data protection training each year?"),
            N_("Most breaches start with a human mistake (wrong recipient, phishing)."),
            (N_("A 30-minute session per year: phishing, passwords, how to report."),),
            ESSENTIAL, N_("CI"), N_("FADP art. 8 para. 1"), N_("GDPR art. 32 para. 4")),
    Measure("G3", "G", N_("Is there a short internal security policy?"),
            N_("One page with the rules makes them known and lets you show what you do."),
            (N_("Write the answers of this checklist as rules on one page and share it."),
             N_("Say what happens if the rules are broken (user charter).")),
            RECOMMENDED, N_("CIAT"), N_("FADP art. 8 para. 1")),
    Measure("G4", "G", N_("Is there a processing regulation for the sensitive processing?"),
            N_("Required for sensitive data on a large scale or high-risk profiling: it describes "
            "the internal organisation, the procedures and the security measures."),
            (N_("Describe who does what, how data is processed and checked, and the measures; "
             "update it regularly and give it to your DPO."),),
            BY_LAW, N_("CIAT"), N_("OPDo art. 5 para. 1 to 3")),
    Measure("G5", "G", N_("Have your processors been checked for security?"),
            N_("You remain responsible for data your service providers process for you."),
            (N_("Answered in the tab Processors and transfers, one processor at a time."),
             N_("Decide which data may go to the cloud before you choose a provider.")),
            ESSENTIAL, N_("CIAT"), N_("FADP art. 9 para. 2"), N_("GDPR art. 28 para. 1"), computed=True),
    Measure("G6", "G", N_("Do you collect only the data you need, with privacy-friendly default "
            "settings?"),
            N_("The law requires data protection from the start: data you do not have cannot "
            "leak."),
            (N_("Remove form fields you do not need; make optional fields really optional."),
             N_("Set tools so that data is shared with as few people as possible by default.")),
            ESSENTIAL, "C", N_("FADP art. 7 para. 1 to 3"), N_("GDPR art. 25 para. 1 and 2")),
]
BY_KEY = {m.key: m for m in MEASURES}

# Answers a person can give
YES, PARTLY, NO, NOT_RELEVANT, UNKNOWN = "yes", "partly", "no", "not_relevant", "unknown"
ANSWERS = {YES: N_("Yes"), PARTLY: N_("Partly"), NO: N_("No"), NOT_RELEVANT: N_("Not relevant"),
           UNKNOWN: N_("Don't know")}
# The same answers inside a sentence ("laptops are encrypted: yes")
ANSWER_WORDS = {YES: N_("yes"), PARTLY: N_("partly"), NO: N_("no"),
                NOT_RELEVANT: N_("not relevant"), UNKNOWN: N_("don't know")}

# One-time import of the old RoPA tick boxes (registre_check.SECURITY_MEASURES).
# processor_control is answered in Processors (G5); "other" becomes a custom measure.
ROPA_IMPORT = {"access_control": ("A1", "A2"), "backup": ("D1",), "encryption": ("B3",),
               "software": ("C1", "C2"), "traceability": ("F1",), "processor_control": ()}

REVIEW_MONTHS = 12  # OPDo art. 1 para. 5: reassess while the processing lasts

# Questions and answers for beginners: (question, answer, source)
FAQ = [
    (N_("We are five volunteers with no IT person. Where do we start?"),
     N_("Start with the measures marked Essential: one login per person, two-step login for "
     "e-mail, automatic updates and a backup. Most take less than an hour and cost nothing."),
     N_("FADP art. 8 para. 1; OPDo art. 1 para. 4 let. b (cost of implementation)")),
    (N_("What does \"appropriate\" security mean?"),
     N_("The law does not give one fixed list. The measures must fit the risk: the more sensitive "
     "the data and the more people concerned, the stronger the protection. This tool shows "
     "the basic measures and what is open; whether the whole is enough stays your decision, "
     "with your DPO's help."),
     N_("FADP art. 8 para. 1 and 2; OPDo art. 1 para. 1 to 4")),
    (N_("What happens if we do nothing?"),
     N_("Not meeting the minimum security requirements on purpose can be fined up to CHF 250,000 "
     "(on complaint, against the responsible person). More often, a breach then harms the "
     "people concerned and the trust in your organisation."),
     N_("FADP art. 61 let. c")),
    (N_("Is Google Drive or Microsoft 365 secure enough?"),
     N_("They offer good security if you turn it on (two-step login, permissions, backups). The "
     "provider is a data processor: check its contract and where the data goes, in the tab "
     "Processors and transfers. A foreign provider may mean a disclosure abroad."),
     N_("FADP art. 9 para. 2, art. 16")),
    (N_("Why should laptops be encrypted?"),
     N_("If an encrypted laptop is lost or stolen, nobody can read the data. In a breach this can "
     "mean that you do not have to inform the people concerned."),
     N_("OPDo art. 3 para. 2 let. a; FADP art. 24 para. 4")),
    (N_("When are logging and a processing regulation required?"),
     N_("When you process sensitive data on a large scale or do high-risk profiling. Logs must "
     "record at least saving, changing, disclosing, deleting and accessing the data, and be "
     "kept for at least one year, separately."),
     N_("OPDo art. 4 para. 1, 4 and 5; OPDo art. 5 para. 1 to 3")),
    (N_("How often should we check the measures?"),
     N_("At least once a year, and when something changes (new tool, new activity, after an "
     "incident). Each answer gets a review date 12 months later."),
     N_("OPDo art. 1 para. 5")),
    (N_("What do we write in the privacy notice about security?"),
     N_("Only the kinds of measures (for example access control, backups, encryption), never "
     "details or gaps. The privacy notice takes them from this page."),
     N_("FADP art. 8; FADP art. 19")),
]
