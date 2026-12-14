"""Entry point for the Foundry test deployment.

In Foundry's Applications panel choose Streamlit and give this file name
(foundry_app.py). It runs the normal dashboard with config/settings.foundry.yaml
layered on top of config/settings.yaml, so only the Foundry adapter is used and
the Signal breadth tab (which needs scipy) is switched off.

Locally:  streamlit run foundry_app.py
"""
import os
import runpy
from pathlib import Path

os.environ.setdefault("QH_SETTINGS", "settings.foundry.yaml")
runpy.run_path(str(Path(__file__).with_name("streamlit_app.py")), run_name="__main__")
