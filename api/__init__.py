"""Castrum DPO web API (FastAPI): a thin layer between the React app and the Python core.

The API reads the request, checks who is signed in and what their role allows, calls the core
modules (rules, storage, exports) and returns JSON. It holds no legal rules and never imports
Streamlit. Run it with: uvicorn api.main:app
"""
