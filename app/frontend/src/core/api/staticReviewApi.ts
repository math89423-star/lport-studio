// frontend/src/core/api/staticReviewApi.ts
/**
 * Phase A 静态审查 API 封装
 *
 * 对应后端路由: /api/reviews/static/*
 */

import { get, post } from '@/utils/request'

export interface StaticReviewSession {
  session_id: string
  run_id: string
  pack_hash: string
  status: 'pack_built' | 'reviewed' | 'lint_failed' | 'decided' | 'stale'
  findings: Finding[]
  proposals: ProposalWithDecision[]
  lint_failures: LintFailure[]
}

export interface Finding {
  finding_id: string
  severity: 'P0' | 'P1' | 'P2'
  dimension: string
  claim: string
  evidence_refs: string[]
}

export interface ReviewOp {
  op: 'replace'
  target: string
  old_value: any
  new_value: any
}

export interface Proposal {
  proposal_id: string
  finding_id: string
  ops: ReviewOp[]
  rationale: string
  expected_effect: string
  evidence_refs: string[]
}

export interface ProposalWithDecision extends Proposal {
  decision: 'pending' | 'approved' | 'rejected' | 'edited' | 'stale'
  human_edited_ops?: ReviewOp[]
  decided_by?: string
  decided_at?: string
  record_id?: string
}

export interface LintFailure {
  code: string
  message: string
  pointer?: string
}

// ── API calls ─────────────────────────────────────────────────────

export function createStaticReview(
  runId: string,
  packMode: string = 'standard',
  reviewerLlmConfigId?: string,
): Promise<StaticReviewSession> {
  return post<StaticReviewSession>('/api/reviews/static', {
    run_id: runId,
    pack_mode: packMode,
    reviewer_llm_config_id: reviewerLlmConfigId || undefined,
  })
}

export function getStaticReview(sessionId: string): Promise<StaticReviewSession> {
  return get<StaticReviewSession>(`/api/reviews/static/${sessionId}`)
}

export function decideProposal(
  sessionId: string,
  proposalId: string,
  decision: 'yes' | 'no' | 'other',
  editedOps?: ReviewOp[],
  decidedBy?: string,
): Promise<StaticReviewSession> {
  return post<StaticReviewSession>(
    `/api/reviews/static/${sessionId}/proposals/${proposalId}/decide`,
    {
      decision,
      edited_ops: decision === 'other' ? editedOps : undefined,
      decided_by: decidedBy,
    },
  )
}
