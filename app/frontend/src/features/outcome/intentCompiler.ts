import type {
  ArtifactPreview,
  AutonomyMode,
  ClarifyingQuestion,
  FileRole,
  GateCheck,
  GateLevel,
  InputFileEntry,
  NodeContract,
  NodeKind,
  OutcomeNode,
  OutcomePlan,
} from './types'

const ACADEMIC_RE = /论文|毕业论文|学位论文|paper|thesis/i
const SLIDES_RE = /答辩|PPT|幻灯片|演示文稿|slides?/i
const REPORT_RE = /调研|报告|白皮书|report/i

const DEFAULT_REFERENCE_COUNT = 20
const DEFAULT_SLIDE_COUNT = 15

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value))
}

function firstMatchInt(prompt: string, patterns: RegExp[]): number | null {
  for (const pattern of patterns) {
    const match = prompt.match(pattern)
    if (!match) continue
    const parsed = Number.parseInt(match[1] || '', 10)
    if (Number.isFinite(parsed)) return parsed
  }
  return null
}

export function extractReferenceCount(prompt: string): number {
  const count = firstMatchInt(prompt, [
    /(?:不少于|至少|不低于|超过|>=?)?\s*(\d+)\s*(?:篇|条|个)\s*(?:参考)?文献/,
    /(?:参考)?文献\s*(?:不少于|至少|不低于|>=?)\s*(\d+)/,
    /(\d+)\s*篇\s*(?:真实)?\s*(?:PDF|pdf)/,
  ])
  return clamp(count ?? DEFAULT_REFERENCE_COUNT, 1, 100)
}

export function extractSlideCount(prompt: string): number {
  const count = firstMatchInt(prompt, [
    /(\d+)\s*页\s*(?:的)?\s*(?:答辩)?\s*(?:PPT|ppt|幻灯片|演示文稿)/,
    /(?:PPT|ppt|幻灯片|演示文稿)\s*(?:共|约|做|生成)?\s*(\d+)\s*页/,
    /(?:答辩)\s*(?:PPT|ppt)\s*(?:共|约|做|生成)?\s*(\d+)\s*页/,
  ])
  return clamp(count ?? DEFAULT_SLIDE_COUNT, 5, 60)
}

export function extractQuotedTitle(prompt: string): string {
  const bookTitle = prompt.match(/《([^》]{2,80})》/)
  if (bookTitle?.[1]) return bookTitle[1].trim()

  const quoteTitle = prompt.match(/[“"]([^”"]{2,80})[”"]/)
  if (quoteTitle?.[1]) return quoteTitle[1].trim()

  const aboutTitle = prompt.match(/关于([^，。；\n]{2,40})的(?:论文|研究|报告)/)
  if (aboutTitle?.[1]) return aboutTitle[1].trim()

  return ''
}

function extOf(name: string): string {
  const index = name.lastIndexOf('.')
  return index >= 0 ? name.slice(index + 1).toLowerCase() : ''
}

export function inferFileRole(name: string): FileRole {
  const ext = extOf(name)
  if (ext === 'docx' || ext === 'doc') return 'template'
  if (ext === 'pdf') return 'reference'
  if (ext === 'pptx' || ext === 'ppt') return 'style'
  if (ext === 'json' || ext === 'md' || ext === 'txt') return 'reference'
  return 'attachment'
}

export function fileRoleLabel(role: FileRole): string {
  const labels: Record<FileRole, string> = {
    template: '模板',
    reference: '参考材料',
    style: '样式参考',
    upstream: '上游成果',
    attachment: '附件',
  }
  return labels[role]
}

export function makeInputFile(name: string, size: number): InputFileEntry {
  const role = inferFileRole(name)
  return {
    id: `file-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    name,
    size,
    ext: extOf(name),
    role,
    roleLabel: fileRoleLabel(role),
  }
}

function gate(id: string, label: string, level: GateLevel): GateCheck {
  return { id, label, level, status: 'pending' }
}

function contract(must: string[], should: string[], mustNot: string[]): NodeContract {
  return { must, should, mustNot }
}

function requiresApproval(order: number, total: number, autonomy: AutonomyMode): boolean {
  if (autonomy === 'auto') return false
  if (autonomy === 'step') return true
  return order < total
}

export function applyAutonomy(plan: OutcomePlan, autonomy: AutonomyMode): OutcomePlan {
  plan.autonomy = autonomy
  plan.contract.autonomy = autonomy
  plan.nodes.forEach(node => {
    node.requiresApproval = requiresApproval(node.order, plan.nodes.length, autonomy)
  })
  return plan
}

export function answerQuestion(plan: OutcomePlan, id: string, answer: string): OutcomePlan {
  const question = plan.questions.find(item => item.id === id)
  if (question) question.answer = answer

  // 题目不是普通字段：它决定检索范围、章节和答辩叙事。补题后必须重新编译，
  // 否则页面会出现“问题已回答、节点还写着待定题目”的假完成。
  if (id === 'title' && answer.trim()) {
    const previousPrompt = plan.prompt
    const previousQuestions = plan.questions.map(item => ({ ...item }))
    const effectivePrompt = `${previousPrompt} 《${answer.trim().replace(/[《》]/g, '')}》`
    const nextPlan = buildOutcomePlan(effectivePrompt, plan.contract.inputFiles, plan.autonomy)
    nextPlan.prompt = previousPrompt
    nextPlan.questions.forEach(nextQuestion => {
      const previous = previousQuestions.find(item => item.id === nextQuestion.id)
      if (previous?.answer) nextQuestion.answer = previous.answer
    })
    Object.assign(plan, nextPlan)
    return plan
  }

  // 意图不明确时先补交付类型，再重新编译，不能在没听懂时直接生成一份假报告。
  if (id === 'intent' && answer.trim()) {
    const previousPrompt = plan.prompt
    const nextPlan = buildOutcomePlan(`${previousPrompt} ${answer}`, plan.contract.inputFiles, plan.autonomy)
    nextPlan.prompt = previousPrompt
    Object.assign(plan, nextPlan)
    return plan
  }

  return plan
}

export function canRunPlan(plan: OutcomePlan | null): boolean {
  if (!plan || plan.nodes.length === 0) return false
  return plan.questions.every(question => {
    if (!question.required) return true
    if (!question.answer.trim()) return false
    // 这是一条必须由用户补材料、而不是用默认值继续的分支。
    if (question.id === 'template' && question.answer === '我补传模板后再跑') return false
    return true
  })
}

function createNode(options: {
  id: string
  order: number
  kind: NodeKind
  title: string
  goal: string
  deliverable: string
  contract: NodeContract
  gateChecks: GateCheck[]
  autonomy: AutonomyMode
  totalNodes: number
}): OutcomeNode {
  return {
    id: options.id,
    order: options.order,
    kind: options.kind,
    title: options.title,
    goal: options.goal,
    deliverable: options.deliverable,
    contract: options.contract,
    gateChecks: options.gateChecks,
    state: 'queued',
    report: null,
    artifacts: [],
    requiresApproval: requiresApproval(options.order, options.totalNodes, options.autonomy),
    repairAttempts: 0,
  }
}

function makeTitleQuestion(): ClarifyingQuestion {
  return {
    id: 'title',
    label: '这篇论文的题目或研究方向是什么？',
    why: '题目决定检索范围、章节结构和答辩叙事；给错方向，后面三个节点都会偏。',
    kind: 'text',
    answer: '',
    required: true,
  }
}

function makeTemplateQuestion(): ClarifyingQuestion {
  return {
    id: 'template',
    label: '命令提到要使用模板，但没有附上模板文件。',
    why: '模板决定引用格式和章节结构；直接套通用模板可能和学校要求不一致。',
    kind: 'choice',
    options: ['按通用学术模板继续', '我补传模板后再跑'],
    answer: '',
    required: true,
  }
}

function makeAssumptions(options: {
  language: string
  templateFile?: InputFileEntry
  referenceCount: number
  slideCount: number
  hasSlides: boolean
  academic: boolean
}): string[] {
  const assumptions = [`${options.language}写作`]

  if (options.academic) {
    assumptions.push(
      options.templateFile
        ? `章节与引用格式从「${options.templateFile.name}」推断`
        : '未检测到模板，按通用学术模板的章节结构执行'
    )
    assumptions.push(`${options.referenceCount} 篇参考文献，必须落到原始 PDF 才算通过`)
  }

  if (options.hasSlides) assumptions.push(`${options.slideCount} 页答辩幻灯片，16:9`)
  assumptions.push('公开文献检索可走云端；正文与 PPT 默认本地生成')
  assumptions.push('硬约束必须满足；未指定项按默认值补全并记录在回执里')
  return assumptions
}

function buildAcademicWritingNode(
  title: string,
  referenceCount: number,
  templateFile: InputFileEntry | undefined,
  autonomy: AutonomyMode,
  totalNodes: number,
): OutcomeNode {
  const templateLabel = templateFile ? `「${templateFile.name}」模板` : '通用学术模板'
  return createNode({
    id: 'writing',
    order: 2,
    kind: 'writing',
    title: '论文文档写作',
    goal: `按${templateLabel}写作《${title}》，确保每条引用都能回链到已核验 PDF。`,
    deliverable: '论文.docx',
    contract: contract(
      ['章节结构与模板一致', '每条引用映射到已核验 PDF', '正文可直接编辑'],
      ['文风克制、论证优先', '图表编号连续'],
      ['伪造引用', '跳过方法或实验章节', '把未核验网页当作参考文献'],
    ),
    gateChecks: [
      gate('docx-parse', 'docx 可打开且结构完整', 'artifact'),
      gate('template-sections', '章节与模板逐项对应', 'contract'),
      gate('citation-map', `引用映射到 ${referenceCount} 篇已核验 PDF`, 'contract'),
      gate('length', '篇幅与章节内容达标', 'semantic'),
    ],
    autonomy,
    totalNodes,
  })
}

function buildSlidesNode(
  title: string,
  slideCount: number,
  autonomy: AutonomyMode,
  totalNodes: number,
  order: number,
): OutcomeNode {
  return createNode({
    id: 'slides',
    order,
    kind: 'slides',
    title: '答辩 PPT 制作',
    goal: `把论文压缩成 ${slideCount} 页答辩 PPT，覆盖研究问题、方法、结果与结论。`,
    deliverable: '答辩.pptx',
    contract: contract(
      ['覆盖论文全部章节', `页数 ${slideCount} 页左右`, '图表与引用可追溯'],
      ['每页只讲一个结论', '答辩节奏 12–15 分钟'],
      ['把论文整段复制到幻灯片', '遗漏研究问题或结论', '使用无法编辑的图片版页面'],
    ),
    gateChecks: [
      gate('pptx-parse', 'pptx 可打开且版式完整', 'artifact'),
      gate('chapter-cover', '论文每章都有对应页', 'contract'),
      gate('slide-count', `页数与 ${slideCount} 页目标一致`, 'contract'),
    ],
    autonomy,
    totalNodes,
  })
}

function buildDeepPlan(
  prompt: string,
  files: InputFileEntry[],
  autonomy: AutonomyMode,
  title: string,
  language: string,
  referenceCount: number,
  slideCount: number,
  hasSlides: boolean,
  templateFile: InputFileEntry | undefined,
): OutcomePlan {
  const totalNodes = hasSlides ? 3 : 2
  const assumptions = makeAssumptions({
    language,
    templateFile,
    referenceCount,
    slideCount,
    hasSlides,
    academic: true,
  })

  const research = createNode({
    id: 'research',
    order: 1,
    kind: 'research',
    title: '材料准备',
    goal: `为《${title}》找到 ${referenceCount} 篇真实参考文献，下载原始 PDF 并完成元数据核验。`,
    deliverable: `${referenceCount} 篇 PDF + references.json`,
    contract: contract(
      [`不少于 ${referenceCount} 篇`, '必须是原始 PDF 文件', '标题 / DOI 与文件内容匹配', '无重复条目'],
      ['近五年文献为主', '覆盖综述与关键方法'],
      ['伪造引用', '只有摘要没有正文', '用网页快照冒充 PDF'],
    ),
    gateChecks: [
      gate('pdf-exists', `PDF 原始文件不少于 ${referenceCount} 篇`, 'artifact'),
      gate('metadata', '标题 / DOI 与 PDF 元数据匹配', 'contract'),
      gate('dedupe', '无重复、无撤稿条目', 'contract'),
      gate('relevance', '主题相关性达到门槛', 'semantic'),
    ],
    autonomy,
    totalNodes,
  })

  const writing = buildAcademicWritingNode(title, referenceCount, templateFile, autonomy, totalNodes)
  const slides = hasSlides
    ? buildSlidesNode(title, slideCount, autonomy, totalNodes, 3)
    : null

  const nodes = [research, writing, ...(slides ? [slides] : [])]
  const deliverables = ['论文.docx', ...(slides ? ['答辩.pptx'] : [])]
  const goal = title
    ? (hasSlides
        ? `围绕《${title}》完成一篇可提交的论文，并把论文压缩成 ${slideCount} 页答辩 PPT。`
        : `围绕《${title}》完成一篇可提交的论文。`)
    : (hasSlides
        ? `题目确认后，系统会围绕题目完成论文，并把论文压缩成 ${slideCount} 页答辩 PPT；其余默认已锁定。`
        : '题目确认后，系统会围绕题目完成一篇可提交的论文；其余默认已锁定。')
  const privacy = '公开文献检索可走云端；论文正文、附件内容与最终 PPT 默认本地处理。'

  const questions: ClarifyingQuestion[] = []
  if (!title) questions.push(makeTitleQuestion())
  if (/模板|template/i.test(prompt) && !templateFile) questions.push(makeTemplateQuestion())

  const contractMust = [
    `题目：${title || '待确认'}`,
    `${language}写作`,
    `参考文献不少于 ${referenceCount} 篇且为真实 PDF`,
    `输出 ${deliverables.join('、')}`,
  ]
  if (templateFile) contractMust.push(`使用模板「${templateFile.name}」`)
  if (hasSlides) contractMust.push(`答辩 PPT 约 ${slideCount} 页`)

  return {
    id: `plan-${Date.now()}`,
    title: title
      ? `《${title}》论文${hasSlides ? ' + 答辩 PPT' : ''}`
      : `论文${hasSlides ? ' + 答辩 PPT' : ''}（题目待确认）`,
    prompt,
    goal,
    deliverables,
    nodes,
    assumptions,
    questions,
    contract: {
      goal,
      deliverables,
      must: contractMust,
      should: ['论证完整、文风克制', '答辩节奏 12–15 分钟', '保留模板的版式与引用格式'],
      mustNot: ['伪造引用', '跳过实验或结论', '把未核验网页当作 PDF', '未公开数据发到云端'],
      acceptance: nodes.flatMap(node => node.gateChecks.map(check => check.label)),
      inputFiles: files,
      privacy,
      budget: '约 8–12 分钟；单节点最多重试 2 次',
      autonomy,
    },
    autonomy,
    createdAt: new Date().toISOString(),
    estimatedLabel: '约 8–12 分钟',
    privacy,
    gateCount: nodes.reduce((sum, node) => sum + node.gateChecks.length, 0),
  }
}

function buildIntentClarificationPlan(
  prompt: string,
  files: InputFileEntry[],
  autonomy: AutonomyMode,
  language: string,
): OutcomePlan {
  const goal = '这句话还没有指向论文、报告或 PPT。先确认交付类型，再生成节点契约；不猜错方向。'
  const privacy = '尚未开始处理文件；确认交付类型后，再决定哪些步骤走云端、哪些留在本地。'
  return {
    id: `plan-${Date.now()}`,
    title: '这次要交付什么？',
    prompt,
    goal,
    deliverables: ['待确认'],
    nodes: [],
    assumptions: [
      `当前识别到语言：${language}`,
      '交付类型不明确，不先生成节点，也不先跑检索',
      '确认类型后再补题目、范围和验收门',
    ],
    questions: [{
      id: 'intent',
      label: '你希望这次最终拿到什么？',
      why: '交付类型决定节点链、验收门和是否检索资料；猜错会让整条链白跑。',
      kind: 'choice',
      options: ['调研报告', '演示 PPT', '论文 + 答辩 PPT'],
      answer: '',
      required: true,
    }],
    contract: {
      goal,
      deliverables: ['待确认'],
      must: ['先确认交付类型'],
      should: ['确认后再补题目与范围'],
      mustNot: ['在意图不明确时直接生成成果'],
      acceptance: [],
      inputFiles: files,
      privacy,
      budget: '约 1 分钟；确认后再估算执行时间',
      autonomy,
    },
    autonomy,
    createdAt: new Date().toISOString(),
    estimatedLabel: '约 1 分钟',
    privacy,
    gateCount: 0,
  }
}

function buildReportPlan(
  prompt: string,
  files: InputFileEntry[],
  autonomy: AutonomyMode,
  title: string,
  language: string,
): OutcomePlan {
  const totalNodes = 2
  const research = createNode({
    id: 'research',
    order: 1,
    kind: 'research',
    title: '资料准备',
    goal: `围绕「${title || '调研主题'}」收集公开资料、案例与可核验来源。`,
    deliverable: '资料包 + references.json',
    contract: contract(
      ['每个关键结论至少有一个来源', '来源可打开核验', '无重复条目'],
      ['优先近两年资料', '覆盖正反案例'],
      ['把营销稿当研究结论', '伪造来源'],
    ),
    gateChecks: [
      gate('sources', '资料文件存在且可打开', 'artifact'),
      gate('source-map', '关键结论都有来源映射', 'contract'),
      gate('relevance', '资料与主题相关', 'semantic'),
    ],
    autonomy,
    totalNodes,
  })

  const writing = createNode({
    id: 'writing',
    order: 2,
    kind: 'writing',
    title: '报告写作',
    goal: `根据资料包生成《${title || '调研报告'}》，输出可编辑的 docx。`,
    deliverable: '调研报告.docx',
    contract: contract(
      ['结构完整、结论明确', '每条结论可回链来源', '正文可直接编辑'],
      ['先结论后论证', '给出可执行建议'],
      ['堆砌资料没有结论', '引用无法回链', '伪造数据'],
    ),
    gateChecks: [
      gate('docx-parse', 'docx 可打开且结构完整', 'artifact'),
      gate('source-map', '每条结论映射到来源', 'contract'),
      gate('actionable', '建议部分可执行', 'semantic'),
    ],
    autonomy,
    totalNodes,
  })

  const nodes = [research, writing]
  const deliverables = ['调研报告.docx']
  const goal = `围绕「${title || '调研主题'}」完成一份有来源、有结论、可执行的调研报告。`
  const privacy = '公开资料可云端检索；报告正文与附件默认本地处理。'

  return {
    id: `plan-${Date.now()}`,
    title: `《${title || '调研主题'}》调研报告`,
    prompt,
    goal,
    deliverables,
    nodes,
    assumptions: [
      `${language}写作`,
      '未指定篇幅时按 6–10 页报告处理',
      '每个关键结论必须能回链来源',
      '公开资料检索可走云端；正文默认本地',
    ],
    questions: title ? [] : [{
      id: 'title',
      label: '这份调研报告的主题是什么？',
      why: '主题决定资料范围和结论方向。',
      kind: 'text',
      answer: '',
      required: true,
    }],
    contract: {
      goal,
      deliverables,
      must: ['主题明确', `${language}写作`, '关键结论有来源', '输出调研报告.docx'],
      should: ['给出可执行建议', '覆盖正反案例'],
      mustNot: ['伪造来源', '堆砌资料没有结论', '未公开数据发到云端'],
      acceptance: nodes.flatMap(node => node.gateChecks.map(check => check.label)),
      inputFiles: files,
      privacy,
      budget: '约 5–8 分钟；单节点最多重试 2 次',
      autonomy,
    },
    autonomy,
    createdAt: new Date().toISOString(),
    estimatedLabel: '约 5–8 分钟',
    privacy,
    gateCount: nodes.reduce((sum, node) => sum + node.gateChecks.length, 0),
  }
}

function buildSlidesPlan(
  prompt: string,
  files: InputFileEntry[],
  autonomy: AutonomyMode,
  title: string,
  language: string,
  slideCount: number,
): OutcomePlan {
  const totalNodes = 2
  const outline = createNode({
    id: 'outline',
    order: 1,
    kind: 'outline',
    title: '内容结构',
    goal: '把主题拆成可演示的叙事结构，明确每页要证明的结论。',
    deliverable: '大纲.md',
    contract: contract(
      ['每页一个结论', '结构覆盖开场、论证、收束', '页数与目标一致'],
      ['答辩节奏 12–15 分钟'],
      ['把整段文档直接搬上幻灯片'],
    ),
    gateChecks: [
      gate('outline-shape', '大纲结构完整', 'artifact'),
      gate('slide-count', `页数与 ${slideCount} 页目标一致`, 'contract'),
    ],
    autonomy,
    totalNodes,
  })

  const slides = buildSlidesNode(title || '演示主题', slideCount, autonomy, totalNodes, 2)
  const nodes = [outline, slides]
  const goal = `把「${title || '演示主题'}」整理成 ${slideCount} 页可讲的 PPT。`
  const privacy = '主题资料可云端检索；最终 PPT 默认本地生成。'

  return {
    id: `plan-${Date.now()}`,
    title: `《${title || '演示主题'}》演示 PPT`,
    prompt,
    goal,
    deliverables: ['演示.pptx'],
    nodes,
    assumptions: [
      `${language}写作`,
      `${slideCount} 页、16:9`,
      '未指定受众时按项目评审处理',
      '最终 PPT 默认本地生成',
    ],
    questions: title ? [] : [{
      id: 'title',
      label: '这份 PPT 的主题和受众是谁？',
      why: '主题和受众决定叙事结构与每页信息密度。',
      kind: 'text',
      answer: '',
      required: true,
    }],
    contract: {
      goal,
      deliverables: ['演示.pptx'],
      must: ['主题明确', `${slideCount} 页左右`, '每页一个结论', '输出可编辑 pptx'],
      should: ['答辩节奏 12–15 分钟', '图表优先于长段落'],
      mustNot: ['整段复制文档', '使用无法编辑的图片版页面', '遗漏结论'],
      acceptance: nodes.flatMap(node => node.gateChecks.map(check => check.label)),
      inputFiles: files,
      privacy,
      budget: '约 4–6 分钟；单节点最多重试 2 次',
      autonomy,
    },
    autonomy,
    createdAt: new Date().toISOString(),
    estimatedLabel: '约 4–6 分钟',
    privacy,
    gateCount: nodes.reduce((sum, node) => sum + node.gateChecks.length, 0),
  }
}

/**
 * 把一句命令 + 文件编译成可执行的成果契约。
 * 这里不做“节点参数表单”，只抓会影响成果的硬约束；其余补默认值并记录假设。
 */
export function buildOutcomePlan(
  prompt: string,
  files: InputFileEntry[],
  autonomy: AutonomyMode,
): OutcomePlan {
  const normalized = prompt.trim()
  const language = /英文|English/i.test(normalized) ? '英文' : '中文'
  const title = extractQuotedTitle(normalized)
  const referenceCount = extractReferenceCount(normalized)
  const slideCount = extractSlideCount(normalized)
  const academic = ACADEMIC_RE.test(normalized)
  const slides = SLIDES_RE.test(normalized)
  const report = REPORT_RE.test(normalized)
  const templateFile = files.find(file => file.role === 'template')

  if (academic) {
    return buildDeepPlan(
      normalized,
      files,
      autonomy,
      title,
      language,
      referenceCount,
      slideCount,
      slides,
      templateFile,
    )
  }

  if (slides) {
    return buildSlidesPlan(normalized, files, autonomy, title, language, slideCount)
  }

  if (report) {
    return buildReportPlan(normalized, files, autonomy, title, language)
  }

  return buildIntentClarificationPlan(normalized, files, autonomy, language)
}

export function artifactKindLabel(kind: ArtifactPreview['kind']): string {
  const labels: Record<ArtifactPreview['kind'], string> = {
    references: '文献包',
    document: '文档',
    slides: '幻灯片',
    manifest: '清单',
  }
  return labels[kind]
}
