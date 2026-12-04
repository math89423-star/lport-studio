// core/types/patrol.ts
/**
 * C5.4 — Patrol Report TypeScript interfaces.
 *
 * Read-only patrol types mirroring Python schemas.
 * All fields are data-only — no execution paths.
 *
 * Blueprint ref: §C5.4 Read-only Patrol UI
 */

// ── PatrolIssue ─────────────────────────────────────────────────────────

export interface PatrolIssue {
  issue_id: string
  issue_type: string
  severity: 'info' | 'warn' | 'block'
  asset_type?: string | null
  anchor_id?: string | null
  blame_layer: string
  evidence: Record<string, unknown>
  risk_flags: string[]
  /** C6: data field only — no execution path in C5 */
  recommended_human_action?: string | null
}

// ── PatrolAssetSummary ──────────────────────────────────────────────────

export interface PatrolAssetSummary {
  asset_type: string
  anchor_id: string
  asset_token?: string | null
  resolution_status: string
  token_verified: boolean
  renderer_gate: string
  fidelity_status?: string | null
  safety_status?: string | null
  provider_sources: string[]
  risk_flags: string[]
}

// ── ReleaseCleanSummary ─────────────────────────────────────────────────

export interface ReleaseCleanSummary {
  scanned: boolean
  clean: boolean
  third_party_files: string[]
  external_source_assets: string[]
  unknown_logs_present: boolean
  notes: string
}

// ── PatrolReport ────────────────────────────────────────────────────────

export interface PatrolReport {
  run_id: string
  patrol_status: 'pass' | 'warn' | 'block'
  issues: PatrolIssue[]
  asset_summaries: PatrolAssetSummary[]
  release_summary?: ReleaseCleanSummary | null
  agent_readable_summary: string
  generated_at: string
  deterministic: boolean
}

// ── Copilot Patrol Message ──────────────────────────────────────────────

export interface CopilotPatrolMessage {
  patrol_status: 'pass' | 'warn' | 'block'
  summary: string
  block_issues: PatrolIssue[]
  warn_issues: PatrolIssue[]
  /** Copilot may explain what actions mean but cannot execute them */
  explanation_note: string
}
