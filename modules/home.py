"""Castrum DPO, home page: what the tool does and one card per module."""
import streamlit as st

# (page file, title, what it does, built yet?) in the order of the top menu
MODULES = [
    ("modules/dashboard.py", "Dashboard",
     "One view of where the organisation stands: open requests, deadlines, the record and "
     "the next actions.", False),
    ("modules/diagnostic.py", "Diagnostic",
     "A short questionnaire that finds the main data protection gaps and says which module "
     "closes each one.", False),
    ("modules/ropa.py", "RoPA",
     "Record of processing activities: check whether a record is required, then describe "
     "each activity, its data, recipients and transfers abroad.", True),
    ("modules/vendors.py", "Vendors and transfers",
     "Service providers that process data for you, their contracts, and data sent to other "
     "countries with the safeguards used.", False),
    ("modules/information.py", "Information",
     "Privacy notices drafted from the record, so what you tell people matches what you do.",
     False),
    ("modules/requests.py", "Requests",
     "Requests from people about their data, above all the right of access: deadline, "
     "identity check, decision, answer and journal.", True),
    ("modules/incidents.py", "Incidents",
     "Data security breaches: log, risk assessment and the notification to the FDPIC when "
     "it is needed.", False),
    ("modules/security.py", "Security",
     "Technical and organisational measures that protect personal data, with owners and "
     "review dates.", False),
    ("modules/dpia.py", "DPIA",
     "Data protection impact assessment for processing that may carry a high risk.", False),
    ("modules/documents.py", "Documents",
     "Exports, templates and other data protection documents of the organisation in one "
     "place.", False),
]

with st.container(border=True, key="home_box"):
    st.markdown('<div class="casebar">Welcome to Castrum DPO</div>', unsafe_allow_html=True)
    st.markdown("Castrum DPO helps associations, NGOs and companies in Switzerland meet their "
                "duties under the Swiss data protection law (LPD) and, where it applies, the "
                "GDPR. Each duty has its own module. Choose an organisation in the top bar, "
                "then open a module below or from the menu.")
    st.caption("A person decides at every step: the tool suggests and drafts, it never sends "
               "anything by itself.")

for number, (page, title, text, built) in enumerate(MODULES):
    if number % 5 == 0:  # one row of five cards, so the rows line up
        columns = st.columns(5)
    with columns[number % 5].container(border=True, key=f"home_card_{number}", height="stretch"):
        st.page_link(page, label=title, icon=":material/arrow_forward:")
        st.caption(text)
        st.markdown(":green-badge[Available]" if built else ":orange-badge[Planned]")
