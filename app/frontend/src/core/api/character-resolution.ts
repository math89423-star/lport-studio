// frontend/src/core/api/character-resolution.ts
/**
 * C4 — Character Resolution API Service
 *
 * Backend routes:
 *   POST /api/anima/character-resolution/preview
 *   POST /api/anima/character-resolution/decision
 *   GET  /api/anima/runs/:run_id/character-resolution-diagnostics
 *
 * Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §C4.5
 */

import { get, post } from '@/utils/request'
import type {
  ResolutionPreviewResponse,
  ResolutionDecisionResponse,
  UserResolutionDecision,
  BatchResolutionDiagnostics,
} from '@/core/types/character-resolution'

// ── Preview ──────────────────────────────────────────────────────────────

export interface PreviewRequest {
  text: string
  locale?: string
  mode?: 'interactive' | 'batch'
}

export async function previewCharacterResolution(
  req: PreviewRequest
): Promise<ResolutionPreviewResponse> {
  return post<ResolutionPreviewResponse>('/anima/character-resolution/preview', {
    text: req.text,
    locale: req.locale || 'zh-CN',
    mode: req.mode || 'interactive',
  })
}

// ── Decision ─────────────────────────────────────────────────────────────

export async function submitResolutionDecision(
  decision: UserResolutionDecision
): Promise<ResolutionDecisionResponse> {
  return post<ResolutionDecisionResponse>('/anima/character-resolution/decision', decision)
}

// ── Diagnostics ──────────────────────────────────────────────────────────

export async function getRunDiagnostics(
  runId: string
): Promise<{ run_id: string; diagnostics: BatchResolutionDiagnostics }> {
  return get(`/anima/runs/${encodeURIComponent(runId)}/character-resolution-diagnostics`)
}
