"""Castrum DPO, home page: what the tool does and one card per module."""
import streamlit as st

import registre_check
import storage
import ui

# (page file, title, what it does, built yet?) in the order of the top menu
MODULES = [
    ("modules/dashboard.py", "Dashboard",
     "One view of where the organisation stands: open requests, deadlines, the record and "
     "the next step.", True),
    ("modules/wizard.py", "Setup wizard",
     "Plain yes/no questions, about one hour: drafts your record, your data processors and "
     "your privacy notice, for you to check and confirm.", True),
    ("modules/ropa.py", "RoPA",
     "Record of processing activities: check whether a record is required, then describe "
     "each activity, its data, recipients and transfers abroad.", True),
    ("modules/processors.py", "Processors and transfers",
     "Data processors (outside services that handle data for you, such as the cloud), their "
     "contracts, and data sent to other countries with the safeguards used.", True),
    ("modules/privacy_notices.py", "Privacy notices",
     "Privacy notice and website cookie notice drafted from the RoPA and the data processors, "
     "so what you tell people matches what you do.", True),
    ("modules/requests.py", "Requests",
     "Requests from people about their data, above all the right of access: deadline, "
     "identity check, decision, answer and journal.", True),
    ("modules/incidents.py", "Incidents",
     "Data security breaches: register, risk assessment, and who must be told by when: the "
     "FDPIC, EU authorities, the people affected or your data controller.", True),
    ("modules/security.py", "Security",
     "Technical and organisational measures that protect personal data, with owners and "
     "review dates.", True),
    ("modules/dpia.py", "DPIA",
     "Data protection impact assessment: check whether one is needed, then rate the risks, "
     "link the measures and approve.", True),
    ("modules/consent_forms.py", "Consent forms",
     "Written consent forms built from the RoPA: one box per purpose, an express box for "
     "sensitive data, a parent block for children; approve, then print and sign.", True),
    ("modules/documents.py", "Documents",
     "Exports, templates and other data protection documents of the organisation in one "
     "place.", False),
]

with st.container(border=True, key="home_box"):
    st.markdown('<div class="casebar">Welcome to Castrum DPO</div>', unsafe_allow_html=True)
    st.markdown("Castrum DPO is an **AI-assisted** tool that helps associations, NGOs and "
                "companies in Switzerland meet their duties under the Swiss data protection "
                "law (LPD) and, where it applies, the GDPR. Each duty has its own module.")
    st.caption("The AI suggests and drafts; a person checks and decides at every step. The "
               "tool never sends anything by itself.")

db = storage.connect()
if ui.get_started(db, storage, registre_check.LEGAL_FORMS):
    wizard = storage.get_wizard(db, ui.current_org())
    if (not wizard or wizard["status"] != "confirmed") and ui.can_open("modules/wizard.py"):
        with st.container(border=True, key="home_wizard"):
            st.markdown("**New here?** The setup wizard asks simple questions and drafts your "
                        "basic documents in one to two hours.")
            st.page_link("modules/wizard.py", label="Start the setup wizard" if not wizard
                         else "Continue the setup wizard", icon=":material/play_arrow:")
    st.caption("Choose an organisation in the top bar, then open a module below or from the "
               "menu.")

MODULES = [module for module in MODULES if ui.can_open(module[0])]  # pages of the role only
for number, (page, title, text, built) in enumerate(MODULES):
    if number % 5 == 0:  # one row of five cards, so the rows line up
        columns = st.columns(5)
    with columns[number % 5].container(border=True, key=f"home_card_{number}", height="stretch"):
        st.page_link(page, label=title, icon=":material/arrow_forward:")
        st.caption(text)
        st.markdown(":green-badge[Available]" if built else ":orange-badge[Planned]")
