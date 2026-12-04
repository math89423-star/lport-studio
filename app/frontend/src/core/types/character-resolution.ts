// frontend/src/core/types/character-resolution.ts
/**
 * C4 — Character Resolution UI Types
 *
 * Mirrors the Python schemas at:
 *   anima_family/resolution_interaction/schemas.py
 *
 * Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §5
 */

// ── Candidate ────────────────────────────────────────────────────────────

export interface ResolutionCandidate {
  candidate_id: string
  asset_token: string
  display_name: string
  series_tag: string
  token_verified: boolean
  confidence: number
  evidence_level: string
  match_type: string
  provider_id: string
}

// ── CharacterResolutionUIState (§5.1) ────────────────────────────────────

export type DisplayStatus =
  | 'verified'
  | 'needs_confirmation'
  | 'ambiguous'
  | 'unresolved'
  | 'blocked'

export type ResolutionStatus =
  | 'resolved_exact'
  | 'resolved_fuzzy'
  | 'ambiguous'
  | 'unresolved'

export interface ProvenanceSummary {
  evidence: string
  token_resolved_by?: string
  name_resolved_by?: string
  appearance_from?: string
  display_name?: string
  not_lport_owned_data: string
}

export interface ResolutionSafety {
  renderer_gate: string  // pass | restrict | block
  safety_flags: string[]
}

export interface ResolutionFidelity {
  asset_token: string
  token_verified: boolean
  required: boolean
  evidence_level: string
  typo_corrected: boolean
}

export interface ResolutionConflict {
  conflict_status: string  // none | conflict_detected | creative_only | no_default_outfit | blocked_by_safety
  conflict_regions: string[]
  suppressed_default_outfit_tags: Record<string, string[]>
  applied_creative_tags: string[]
  support_tags: string[]
  character_token: string
}

export interface CharacterResolutionUIState {
  anchor_id: string
  raw_user_mention: string
  display_status: DisplayStatus
  resolution_status: ResolutionStatus
  selected_candidate: ResolutionCandidate | null
  candidates: ResolutionCandidate[]
  warnings: string[]
  provenance_summary: ProvenanceSummary
  safety: ResolutionSafety
  fidelity: ResolutionFidelity | null
  conflict: ResolutionConflict | null
  diagnostics: Record<string, unknown>
}

// ── UserResolutionDecision (§5.2) ────────────────────────────────────────

export type DecisionType =
  | 'confirm_candidate'
  | 'choose_candidate'
  | 'reject_all'
  | 'render_as_text'
  | 'edit_query'

export type DecisionSource =
  | 'frontend_character_selector'
  | 'copilot_clarification'

export interface UserResolutionDecision {
  anchor_id: string
  decision_type: DecisionType
  chosen_asset_token?: string | null
  chosen_candidate_id?: string | null
  user_visible_label: string
  requires_reverify: boolean
  created_at: string
  source: DecisionSource
  new_query_text?: string | null
  fallback_description?: string | null
  provenance?: Record<string, string>
}

// ── BatchResolutionDiagnostics (§5.3) ────────────────────────────────────

export interface AnchorBatchDetail {
  anchor_id: string
  raw_user_mention: string
  display_status: string
  resolution_status: string
  batch_action: string  // continue | continue_with_diagnostics | fallback_raw_mention_no_top1 | fallback_descriptive | route_terminated
  warnings?: string[]
  candidates_available?: number
}

export interface BatchResolutionDiagnostics {
  mode: string
  unresolved_mentions: string[]
  ambiguous_mentions: string[]
  fuzzy_mentions: string[]
  fallback_used: boolean
  unknown_character_query_log_written: boolean
  safe_to_continue: boolean
  agent_summary: string
  per_anchor_details: AnchorBatchDetail[]
  generated_at: string
  run_id: string
}

// ── API Response Types ───────────────────────────────────────────────────

export interface ResolutionPreviewResponse {
  ui_states: CharacterResolutionUIState[]
  batch_diagnostics: BatchResolutionDiagnostics | null
  provider_diagnostics: Record<string, unknown>
  release_boundary: {
    external_providers_used: string[]
    not_lport_owned_data: boolean
  }
}

export interface ResolutionDecisionResponse {
  accepted: boolean
  reason: string
  requires_reverify: boolean
  updated_anchor: Record<string, unknown> | null
  diagnostics: Record<string, unknown>
}

// ── Copilot Clarification Types (C4.2) ───────────────────────────────────

export type CopilotClarificationType =
  | 'fuzzy_confirmation'
  | 'ambiguous_selection'
  | 'unresolved_fallback'
  | 'safety_block_explanation'
  | 'verified_silent'

export interface CopilotClarificationMessage {
  type: CopilotClarificationType
  anchor_id: string
  raw_user_mention: string
  message: string
  candidates?: ResolutionCandidate[]
  warnings?: string[]
}
