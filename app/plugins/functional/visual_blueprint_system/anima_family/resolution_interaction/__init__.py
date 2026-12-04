"""
C4 — Resolution Interaction Layer.

User interaction and robustness layer that exposes Node R / C2 / C3
resolution state to the frontend, Copilot, and batch diagnostics systems.

Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md

C4 is NOT a character library, NOT prompt quality tuning.
C4 IS the user interaction and robustness layer.
"""

from .schemas import (
    CharacterResolutionUIState,
    UserResolutionDecision,
    BatchResolutionDiagnostics,
)

from .ui_state_builder import (
    build_resolution_ui_state,
    build_all_ui_states,
)

from .decision_handler import (
    validate_user_decision,
    apply_user_decision,
)

from .batch_diagnostics import (
    generate_batch_diagnostics,
    write_unknown_character_query_log,
)

__all__ = [
    # Schemas
    "CharacterResolutionUIState",
    "UserResolutionDecision",
    "BatchResolutionDiagnostics",
    # UI State Builder
    "build_resolution_ui_state",
    "build_all_ui_states",
    # Decision Handler
    "validate_user_decision",
    "apply_user_decision",
    # Batch Diagnostics
    "generate_batch_diagnostics",
    "write_unknown_character_query_log",
]
