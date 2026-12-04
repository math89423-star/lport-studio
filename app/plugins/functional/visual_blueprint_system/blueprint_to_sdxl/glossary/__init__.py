"""
Deprecated compatibility shim.

The SDXL glossary has moved to:
    sdxl_assets.glossary

This shim exists only during the SDXL consolidation migration.
Do not add new imports to blueprint_to_sdxl.glossary.
"""
from sdxl_assets.glossary import *  # noqa: F401,F403
