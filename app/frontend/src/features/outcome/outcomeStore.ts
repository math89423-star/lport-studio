import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  answerQuestion as setQuestionAnswer,
  applyAutonomy,
  buildOutcomePlan,
  canRunPlan,
  makeInputFile,
} from './intentCompiler'
import { buildArtifactsForNode } from './demoArtifacts'
import type {
  ArtifactRef,
  AutonomyMode,
  ClarifyingQuestion,
  GateCheck,
  GateReport,
  InputFileEntry,
  NodeDurations,
  OutcomeException,
  OutcomeNode,
  OutcomePhase,
  OutcomePlan,
} from './types'

function copyChecks(node: OutcomeNode): GateCheck[] {
  return node.gateChecks.map(check => ({ ...check }))
}

function passReport(node: OutcomeNode, evidenceOverride?: string): GateReport {
  const checks = copyChecks(node).map(check => ({
    ...check,
    status: 'pass' as const,
    evidence:
      evidenceOverride ||
      (check.level === 'artifact'
        ? '文件存在且可解析'
        : check.level === 'contract'
          ? '契约已核验'
          : '评委检查通过'),
  }))
  return {
    status: 'pass',
    passed: checks.length,
    total: checks.length,
    checks,
  }
}

function failReport(node: OutcomeNode): GateReport {
  const checks = copyChecks(node)
  const failIds = new Set(['pdf-exists', 'metadata'])
  const checksWithStatus = checks.map(check => {
    if (failIds.has(check.id)) {
      return {
        ...check,
        status: 'fail' as const,
        evidence:
          check.id === 'pdf-exists'
            ? '18 / 20 篇 PDF 可打开'
            : '2 篇标题 / DOI 与元数据不匹配',
      }
    }
    return { ...check, status: 'pass' as const, evidence: '已通过' }
  })
  const passed = checksWithStatus.filter(check => check.status === 'pass').length
  return {
    status: 'fail',
    passed,
    total: checksWithStatus.length,
    checks: checksWithStatus,
  }
}

function nodeDuration(node: OutcomeNode, durations: NodeDurations) {
  const duration = durations[node.id]
  if (!duration) return undefined
  return duration.end ? Math.round((duration.end - duration.start) / 1000) : undefined
}

export const useOutcomeStore = defineStore('outcome', () => {
  const prompt = ref('')
  const files = ref<InputFileEntry[]>([])
  const autonomy = ref<AutonomyMode>('auto')
  const plan = ref<OutcomePlan | null>(null)
  const phase = ref<OutcomePhase>('idle')
  const activeNodeId = ref<string | null>(null)
  const exception = ref<OutcomeException | null>(null)
  const simulateFailure = ref(false)
  const durations = ref<NodeDurations>({})

  let timer: ReturnType<typeof setTimeout> | null = null

  const canRun = computed(() => canRunPlan(plan.value))
  const isRunning = computed(() => phase.value === 'running' || phase.value === 'awaiting' || phase.value === 'exception')
  const currentNodes = computed(() => plan.value?.nodes ?? [])
  const completedNodes = computed(() => currentNodes.value.filter(node => node.state === 'passed').length)
  const allArtifacts = computed<ArtifactRef[]>(() =>
    currentNodes.value.flatMap(node => node.artifacts)
  )
  const gateSummary = computed(() => {
    const checks = currentNodes.value.flatMap(node => node.report?.checks ?? [])
    const total = checks.length
    const passed = checks.filter(check => check.status === 'pass').length
    return { passed, total }
  })
  const pendingQuestionCount = computed(() =>
    (plan.value?.questions ?? []).filter(question => question.required && !question.answer.trim()).length
  )
  const runDuration = computed(() => {
    const entries = Object.values(durations.value)
    if (!entries.length) return undefined
    const first = Math.min(...entries.map(item => item.start))
    const last = Math.max(...entries.map(item => item.end ?? Date.now()))
    return Math.round((last - first) / 1000)
  })

  function clearTimer() {
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  function schedule(fn: () => void, ms: number) {
    clearTimer()
    timer = setTimeout(fn, ms)
  }

  function setPrompt(value: string) {
    prompt.value = value
  }

  function setAutonomy(mode: AutonomyMode) {
    autonomy.value = mode
    if (plan.value && (phase.value === 'ready' || phase.value === 'idle')) {
      applyAutonomy(plan.value, mode)
    }
  }

  function addFiles(input: FileList | File[]) {
    const incoming = Array.from(input)
    const existing = new Set(files.value.map(file => `${file.name}:${file.size}`))
    const fresh = incoming
      .map(file => makeInputFile(file.name, file.size))
      .filter(file => {
        const key = `${file.name}:${file.size}`
        if (existing.has(key)) return false
        existing.add(key)
        return true
      })
    files.value = [...files.value, ...fresh]
  }

  function removeFile(id: string) {
    files.value = files.value.filter(file => file.id !== id)
  }

  function buildPlan(): OutcomePlan | null {
    if (!prompt.value.trim()) return null
    clearTimer()
    exception.value = null
    simulateFailure.value = false
    durations.value = {}
    const nextPlan = buildOutcomePlan(prompt.value, files.value, autonomy.value)
    plan.value = nextPlan
    phase.value = 'ready'
    activeNodeId.value = null
    return nextPlan
  }

  function answerQuestion(id: string, answer: string) {
    if (!plan.value) return
    setQuestionAnswer(plan.value, id, answer)
  }

  function createNodeExecution(node: OutcomeNode) {
    node.state = 'running'
    node.report = null
    node.artifacts = []
    node.durationMs = undefined
    durations.value = { ...durations.value, [node.id]: { start: Date.now() } }
  }

  function settleNode(node: OutcomeNode) {
    if (!plan.value || node.state !== 'checking') return

    if (simulateFailure.value && node.kind === 'research' && node.repairAttempts === 0) {
      node.report = failReport(node)
      node.state = 'failed'
      durations.value[node.id] = { ...durations.value[node.id], end: Date.now() }
      node.durationMs = nodeDuration(node, durations.value)
      activeNodeId.value = null
      phase.value = 'exception'
      exception.value = {
        nodeId: node.id,
        title: '材料验收未通过',
        message: '18 篇 PDF 通过，2 篇标题 / DOI 与元数据不匹配。上游不能带着坏材料进入论文写作。',
        checks: node.report.checks.filter(check => check.status === 'fail'),
        repairLabel: '自动补检并替换 2 篇',
        attempt: 1,
      }
      // 只演练一次；修复或重跑时不再人为失败。
      simulateFailure.value = false
      return
    }

    node.report = passReport(node)
    node.artifacts = buildArtifactsForNode(node, plan.value)
    node.state = node.requiresApproval ? 'awaiting' : 'passed'
    durations.value[node.id] = { ...durations.value[node.id], end: Date.now() }
    node.durationMs = nodeDuration(node, durations.value)
    activeNodeId.value = null

    if (node.state === 'awaiting') {
      phase.value = 'awaiting'
    } else {
      phase.value = 'running'
      schedule(runNext, 260)
    }
  }

  function checkNode(node: OutcomeNode) {
    if (!plan.value || node.state !== 'running') return
    node.state = 'checking'
    activeNodeId.value = node.id
    schedule(() => settleNode(node), 820)
  }

  function runNext() {
    if (!plan.value) return
    const next = plan.value.nodes.find(node => node.state === 'queued')
    if (!next) {
      const failed = plan.value.nodes.find(node => node.state === 'failed')
      if (failed) {
        phase.value = 'exception'
      } else {
        const awaiting = plan.value.nodes.find(node => node.state === 'awaiting')
        phase.value = awaiting ? 'awaiting' : 'done'
      }
      activeNodeId.value = null
      return
    }
    activeNodeId.value = next.id
    createNodeExecution(next)
    schedule(() => checkNode(next), 980)
  }

  function start() {
    if (!plan.value || !canRun.value) return false
    clearTimer()
    exception.value = null
    durations.value = {}
    plan.value.nodes.forEach(node => {
      node.state = 'queued'
      node.report = null
      node.artifacts = []
      node.durationMs = undefined
      node.repairAttempts = 0
      node.repairNote = undefined
    })
    phase.value = 'running'
    schedule(runNext, 320)
    return true
  }

  function approveCurrent() {
    if (!plan.value || phase.value !== 'awaiting') return
    const node = plan.value.nodes.find(item => item.state === 'awaiting')
    if (!node) return
    node.state = 'passed'
    if (!node.report) node.report = passReport(node)
    if (!node.artifacts.length) node.artifacts = buildArtifactsForNode(node, plan.value)
    if (!durations.value[node.id]?.end) {
      durations.value[node.id] = { ...durations.value[node.id], end: Date.now() }
      node.durationMs = nodeDuration(node, durations.value)
    }
    phase.value = 'running'
    schedule(runNext, 280)
  }

  function completeAfterRepair(node: OutcomeNode) {
    if (!plan.value || node.state !== 'repairing') return
    node.report = passReport(node, '已补检并复验通过')
    node.artifacts = buildArtifactsForNode(node, plan.value)
    node.state = node.requiresApproval ? 'awaiting' : 'passed'
    node.repairNote = '已自动补检并复验通过'
    durations.value[node.id] = { ...durations.value[node.id], end: Date.now() }
    node.durationMs = nodeDuration(node, durations.value)
    activeNodeId.value = null
    if (node.state === 'awaiting') {
      phase.value = 'awaiting'
    } else {
      phase.value = 'running'
      schedule(runNext, 260)
    }
  }

  function repairException() {
    if (!plan.value || !exception.value) return
    const node = plan.value.nodes.find(item => item.id === exception.value?.nodeId)
    if (!node) return
    node.state = 'repairing'
    node.repairAttempts += 1
    node.report = null
    exception.value = null
    phase.value = 'running'
    activeNodeId.value = node.id
    schedule(() => completeAfterRepair(node), 920)
  }

  function rerunFailedNode() {
    if (!plan.value || !exception.value) return
    const failed = plan.value.nodes.find(item => item.id === exception.value?.nodeId)
    if (!failed) return
    plan.value.nodes.forEach(node => {
      if (node.order >= failed.order) {
        node.state = 'queued'
        node.report = null
        node.artifacts = []
        node.durationMs = undefined
        node.repairAttempts = 0
        node.repairNote = undefined
        delete durations.value[node.id]
      }
    })
    exception.value = null
    simulateFailure.value = false
    phase.value = 'running'
    activeNodeId.value = null
    schedule(runNext, 320)
  }

  function armFailure() {
    if (phase.value !== 'ready') return
    simulateFailure.value = true
  }

  function disarmFailure() {
    simulateFailure.value = false
  }

  function editPlan() {
    clearTimer()
    plan.value = null
    phase.value = 'idle'
    exception.value = null
    activeNodeId.value = null
    durations.value = {}
  }

  function reset() {
    clearTimer()
    prompt.value = ''
    files.value = []
    autonomy.value = 'auto'
    plan.value = null
    phase.value = 'idle'
    exception.value = null
    activeNodeId.value = null
    simulateFailure.value = false
    durations.value = {}
  }

  function questionById(id: string): ClarifyingQuestion | undefined {
    return plan.value?.questions.find(question => question.id === id)
  }

  return {
    prompt,
    files,
    autonomy,
    plan,
    phase,
    activeNodeId,
    exception,
    simulateFailure,
    durations,
    canRun,
    isRunning,
    currentNodes,
    completedNodes,
    allArtifacts,
    gateSummary,
    pendingQuestionCount,
    runDuration,
    setPrompt,
    setAutonomy,
    addFiles,
    removeFile,
    buildPlan,
    answerQuestion,
    start,
    approveCurrent,
    repairException,
    rerunFailedNode,
    armFailure,
    disarmFailure,
    editPlan,
    reset,
    questionById,
  }
})
