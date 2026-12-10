"""Small helpers shared by the Castrum DPO modules."""
import streamlit as st


def coming_soon(title: str, law: str, purpose: str, covers: list, builds_on: str) -> None:
    """Page for a module that is planned but not built yet."""
    with st.container(border=True, key="soon_box"):
        st.markdown(f'<div class="casebar">{title}</div>', unsafe_allow_html=True)
        st.markdown(":orange-badge[Planned, not built yet] " + f":gray-badge[{law}]")
        st.write(purpose)
        st.markdown("**Will cover**\n\n" + "\n".join(f"- {item}" for item in covers))
        st.caption(builds_on)
