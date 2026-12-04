// frontend/src/composables/useStaticReview.ts
/**
 * Phase A 静态审查 composable — 封装审查状态管理。
 */

import { ref } from 'vue'
import type {
  StaticReviewSession,
  ReviewOp,
} from '@/core/api/staticReviewApi'
import {
  createStaticReview as apiCreate,
  getStaticReview as apiGet,
  decideProposal as apiDecide,
} from '@/core/api/staticReviewApi'

export function useStaticReview() {
  const session = ref<StaticReviewSession | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function createReview(runId: string, packMode = 'standard') {
    loading.value = true
    error.value = null
    try {
      session.value = await apiCreate(runId, packMode)
    } catch (e: any) {
      error.value = e?.message || String(e)
      session.value = null
    } finally {
      loading.value = false
    }
  }

  async function fetchReview(sessionId: string) {
    loading.value = true
    error.value = null
    try {
      session.value = await apiGet(sessionId)
    } catch (e: any) {
      error.value = e?.message || String(e)
    } finally {
      loading.value = false
    }
  }

  async function decide(
    proposalId: string,
    decision: 'yes' | 'no' | 'other',
    editedOps?: ReviewOp[],
  ) {
    if (!session.value) return
    loading.value = true
    error.value = null
    try {
      session.value = await apiDecide(
        session.value.session_id,
        proposalId,
        decision,
        editedOps,
      )
    } catch (e: any) {
      error.value = e?.message || String(e)
    } finally {
      loading.value = false
    }
  }

  function clear() {
    session.value = null
    error.value = null
  }

  return {
    session,
    loading,
    error,
    createReview,
    fetchReview,
    decide,
    clear,
  }
}
