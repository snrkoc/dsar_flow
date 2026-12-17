"""Castrum DPO, home page: what the tool does and one card per module, grouped like the menu."""
import streamlit as st

import dashboard
import menu
import progress
import registre_check
import storage
import ui
import ui_lang
from ui_lang import _
from i18n import N_

# (page file, title, what it does, built yet?); shown under the menu sections (menu.py)
MODULES = [
    ("modules/dashboard.py", N_("Dashboard"),
     N_("One view of where the organisation stands: open requests, deadlines, the record and "
     "the next step."), True),
    ("modules/data_flow.py", N_("Data flow map"),
     N_("One picture of where personal data comes from and where it goes, drawn from the RoPA "
     "and the data processors, with flows abroad and sensitive data in colour."), True),
    ("modules/wizard.py", N_("Setup wizard"),
     N_("Plain yes/no questions, about one hour: drafts your record, your data processors and "
     "your privacy notice, for you to check and confirm."), True),
    ("modules/gap_analysis.py", N_("Gap analysis"),
     N_("Once a year: do you really do what the law asks? Checks what the tool knows, asks the "
     "rest, and lists the gaps by importance with one button each to fix them."), True),
    ("modules/ropa.py", N_("RoPA"),
     N_("Record of processing activities: check whether a record is required, then describe "
     "each activity, its data, recipients and transfers abroad."), True),
    ("modules/processors.py", N_("Processors and transfers"),
     N_("Data processors (outside services that handle data for you, such as the cloud), their "
     "contracts, and data sent to other countries with the safeguards used."), True),
    ("modules/privacy_notices.py", N_("Privacy notices"),
     N_("Privacy notice and website cookie notice drafted from the RoPA and the data processors, "
     "so what you tell people matches what you do."), True),
    ("modules/requests.py", N_("Requests"),
     N_("Requests from people about their data, above all the right of access: deadline, "
     "identity check, decision, answer and journal."), True),
    ("modules/incidents.py", N_("Incidents"),
     N_("Data security breaches: register, risk assessment, and who must be told by when: the "
     "FDPIC, EU authorities, the people affected or your data controller."), True),
    ("modules/security.py", N_("Security"),
     N_("Technical and organisational measures that protect personal data, with owners and "
     "review dates."), True),
    ("modules/dpia.py", N_("DPIA"),
     N_("Data protection impact assessment: check whether one is needed, then rate the risks, "
     "link the measures and approve."), True),
    ("modules/consent_forms.py", N_("Consent forms"),
     N_("Written consent forms built from the RoPA: one box per purpose, an express box for "
     "sensitive data, a parent block for children; approve, then print and sign."), True),
    ("modules/documents.py", N_("Document library"),
     N_("Exports, templates and other data protection documents of the organisation in one "
     "place."), False),
]

with st.container(border=True, key="home_box"):
    st.markdown(_('<div class="casebar">Welcome to Castrum DPO</div>'), unsafe_allow_html=True)
    st.markdown(_("Castrum DPO is an **AI-assisted** tool that helps associations, NGOs and "
                "companies in Switzerland meet their duties under the Swiss data protection "
                "law (FADP) and, where it applies, the GDPR. Each duty has its own module."))
    st.caption(_("The AI suggests and drafts; a person checks and decides at every step. The "
               "tool never sends anything by itself."))

db = storage.connect()
if ui.get_started(db, storage, registre_check.LEGAL_FORMS):
    steps = ui_lang.tr(progress.onboarding_steps(dashboard.collect(db, ui.current_org())))
    if not progress.onboarding_complete(steps):  # step by step until the basics are done
        ui.onboarding_box(steps, progress, "home_start")
    st.caption(_("Choose an organisation in the top bar, then open a module below or from the "
               "menu."))

BY_PATH = {module[0].removeprefix("modules/").removesuffix(".py").replace("_", "-"): module
           for module in MODULES}
for section in menu.SECTIONS:  # one row of cards per section, pages of the role only
    modules = [BY_PATH[page] for page in section.pages if ui.can_open(BY_PATH[page][0])]
    if not modules:
        continue
    st.markdown(f"##### {_(section.title)}")
    for number, (page, title, text, built) in enumerate(modules):
        if number % 3 == 0:  # three cards per row
            columns = st.columns(3)
        with columns[number % 3].container(border=True, key=f"home_card_{page[8:-3]}",
                                       height="stretch"):
            st.page_link(page, label=_(title), icon=":material/arrow_forward:")
            st.caption(_(text))
            st.markdown(_(":green-badge[Available]") if built else _(":orange-badge[Planned]"))
