# backend/app/api/core/templates/__init__.py

from .template_common import settings_bp
from .template_crud import crud_bp
from .template_cloud import cloud_bp
from .template_scan import scan_bp
from .template_params import params_bp
from .template_assets import assets_bp

__all__ = [
    'settings_bp',
    'crud_bp',
    'cloud_bp',
    'scan_bp',
    'params_bp',
    'assets_bp',
]
