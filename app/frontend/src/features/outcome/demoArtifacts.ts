import { extractReferenceCount, extractSlideCount } from './intentCompiler'
import type { ArtifactRef, OutcomeNode, OutcomePlan, ReferenceItem } from './types'

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function buildReferences(plan: OutcomePlan, count: number): ReferenceItem[] {
  const topic = plan.title.replace(/[《》]/g, '').replace(/论文 \+ 答辩 PPT|论文|调研报告|演示 PPT/g, '').trim()
  return Array.from({ length: count }, (_, index) => {
    const n = index + 1
    return {
      id: `demo-ref-${pad(n)}`,
      title: `演示文献 ${pad(n)} · ${topic || '成果编排'}相关研究`,
      authors: `示例作者 ${pad((n % 4) + 1)} 等`,
      year: String(2026 - (n % 5)),
      source: '演示来源 · 仅用于界面预览',
      pdf: true,
      verified: true,
    }
  })
}

function referenceArtifact(node: OutcomeNode, plan: OutcomePlan): ArtifactRef {
  const count = extractReferenceCount(plan.prompt)
  return {
    id: `${node.id}-pdf-set`,
    nodeId: node.id,
    name: '参考文献包',
    kind: 'pdf-set',
    meta: `${count} 篇 PDF + references.json`,
    sizeLabel: `${Math.max(12, count * 1.4).toFixed(0)} MB`,
    demo: true,
    preview: {
      kind: 'references',
      note: '每篇 PDF 都完成了文件存在性与标题 / DOI 匹配检查。',
      items: buildReferences(plan, count),
    },
  }
}

function manifestArtifact(node: OutcomeNode, plan: OutcomePlan): ArtifactRef {
  const count = extractReferenceCount(plan.prompt)
  return {
    id: `${node.id}-manifest`,
    nodeId: node.id,
    name: 'references.json',
    kind: 'json',
    meta: '编排层读取的验收清单',
    sizeLabel: '18 KB',
    demo: true,
    preview: {
      kind: 'manifest',
      data: {
        source: 'demo',
        artifact: 'references',
        expected: count,
        verified: count,
        checks: ['file_exists', 'title_match', 'doi_match', 'dedupe'],
        note: '接入执行器后，这里是真实文件 hash 与 DOI 映射。',
      },
    },
  }
}

function documentSections(plan: OutcomePlan, academic: boolean): Array<{ heading: string; body: string }> {
  const topic = plan.title.replace(/[《》]/g, '').replace(/论文 \+ 答辩 PPT|论文|调研报告|演示 PPT/g, '').trim() || '本主题'
  if (academic) {
    return [
      {
        heading: '摘要',
        body: `本文围绕「${topic}」建立一条可复现的技术路线，重点回答它为什么成立、在哪些边界内成立，以及如何被验收。`,
      },
      {
        heading: '1 绪论',
        body: '研究背景、问题定义与本文的主要贡献。这里保留可直接编辑的正文结构，而不是把内容锁进图片。',
      },
      {
        heading: '2 相关工作',
        body: '按主题聚类梳理已有路线，指出它们在数据、成本、可观测性或隐私边界上的缺口。',
      },
      {
        heading: '3 研究框架与方法',
        body: '给出总体框架、关键模块、输入输出契约与失败恢复策略；每个模块都能对应到后续实验。',
      },
      {
        heading: '4 实验与结果',
        body: '说明数据集、基线、评价口径与主要结果；图表编号连续，结论可以回链到实验记录。',
      },
      {
        heading: '5 讨论',
        body: '讨论适用边界、失败案例与工程代价，避免把演示环境的结果过度外推。',
      },
      {
        heading: '6 结论',
        body: '总结可复用的结论，并给出下一步验证方向。',
      },
      {
        heading: '参考文献',
        body: '20 条引用均映射到已核验的原始 PDF；此处只展示演示占位内容。',
      },
    ]
  }

  return [
    { heading: '摘要', body: `本报告围绕「${topic}」整理现状、关键判断与可执行建议。` },
    { heading: '1 背景与问题', body: '说明为什么现在需要重新审视这件事，以及读者最该关注的变化。' },
    { heading: '2 现状与案例', body: '用可核验来源梳理现有做法，区分事实、推断和营销话术。' },
    { heading: '3 关键发现', body: '给出三到五条有来源支撑的判断，并标注不确定性。' },
    { heading: '4 建议', body: '把结论翻译成可执行动作，标出优先级、成本和失败信号。' },
    { heading: '5 附录', body: '来源清单与术语表。' },
  ]
}

function writingArtifact(node: OutcomeNode, plan: OutcomePlan): ArtifactRef {
  const academic = /论文/.test(plan.title)
  const sections = documentSections(plan, academic)
  const name = academic ? '论文.docx' : '调研报告.docx'
  const title = plan.title.replace(/ \+ 答辩 PPT/g, '').replace(/[《》]/g, '')
  return {
    id: `${node.id}-docx`,
    nodeId: node.id,
    name,
    kind: 'docx',
    meta: academic ? `8 章 · 12,480 字 · 20 条引用` : `6 章 · 5,200 字 · 来源可回链`,
    sizeLabel: academic ? '1.8 MB' : '860 KB',
    demo: true,
    preview: {
      kind: 'document',
      title,
      subtitle: academic ? '演示论文预览 · 可编辑 docx' : '演示报告预览 · 可编辑 docx',
      meta: academic ? ['中文', '8 章', '20 条引用', '模板已套用'] : ['中文', '6 章', '来源已映射'],
      abstract: academic
        ? `本文围绕「${title}」给出一条从问题定义到验收的完整路线。当前为界面演示稿，接入执行器后展示真实正文。`
        : `本报告围绕「${title}」整理关键发现与可执行建议。当前为界面演示稿，接入执行器后展示真实正文。`,
      sections,
      citationCount: academic ? 20 : 8,
    },
  }
}

const SLIDE_TEMPLATES: Array<{ title: string; bullets: string[] }> = [
  { title: '封面', bullets: ['论文题目', '答辩人 / 导师', '日期'] },
  { title: '研究背景', bullets: ['问题为什么现在重要', '现有方案的缺口'] },
  { title: '问题定义', bullets: ['研究问题', '边界与假设'] },
  { title: '文献综述', bullets: ['三条主要路线', '尚未解决的关键点'] },
  { title: '研究框架', bullets: ['总体架构', '节点与验收门'] },
  { title: '方法设计', bullets: ['输入 / 输出契约', '失败恢复'] },
  { title: '实验设计', bullets: ['数据集与基线', '评价口径'] },
  { title: '主要结果', bullets: ['核心指标', '与基线的对比'] },
  { title: '消融与鲁棒性', bullets: ['关键模块贡献', '失败案例分析'] },
  { title: '工程代价', bullets: ['时延 / 成本', '隐私边界'] },
  { title: '讨论', bullets: ['适用边界', '不能外推的部分'] },
  { title: '结论', bullets: ['三条可复用结论', '下一步验证'] },
  { title: '创新点', bullets: ['结果导向编排', '验收门与自愈'] },
  { title: '局限', bullets: ['样本规模', '长期运行风险'] },
  { title: '致谢 / Q&A', bullets: ['感谢聆听', '欢迎提问'] },
]

function slidesArtifact(node: OutcomeNode, plan: OutcomePlan): ArtifactRef {
  const count = extractSlideCount(plan.prompt)
  const slides = Array.from({ length: count }, (_, index) => {
    const template = SLIDE_TEMPLATES[index % SLIDE_TEMPLATES.length]
    return {
      title: template.title,
      bullets: index < SLIDE_TEMPLATES.length ? template.bullets : ['演示扩展页', '接入执行器后替换为真实内容'],
    }
  })
  return {
    id: `${node.id}-pptx`,
    nodeId: node.id,
    name: plan.title.includes('答辩') ? '答辩.pptx' : '演示.pptx',
    kind: 'pptx',
    meta: `${count} 页 · 16:9 · 可编辑`,
    sizeLabel: `${Math.max(3.2, count * 0.24).toFixed(1)} MB`,
    demo: true,
    preview: {
      kind: 'slides',
      title: plan.title.replace(/ \+ 答辩 PPT/g, '').replace(/[《》]/g, ''),
      subtitle: '演示幻灯片预览 · 接入执行器后替换为真实页面',
      slides,
    },
  }
}

function outlineArtifact(node: OutcomeNode, plan: OutcomePlan): ArtifactRef {
  return {
    id: `${node.id}-outline`,
    nodeId: node.id,
    name: '大纲.md',
    kind: 'markdown',
    meta: '每页一个结论',
    sizeLabel: '12 KB',
    demo: true,
    preview: {
      kind: 'document',
      title: plan.title.replace(/[《》]/g, ''),
      subtitle: '演示大纲 · 可编辑 Markdown',
      meta: ['中文', '15 页', '答辩节奏 12–15 分钟'],
      abstract: '把主题拆成开场、论证和收束三段，每页只承担一个结论。',
      sections: SLIDE_TEMPLATES.slice(0, 10).map((slide, index) => ({
        heading: `${pad(index + 1)} ${slide.title}`,
        body: slide.bullets.join('；'),
      })),
      citationCount: 0,
    },
  }
}

export function buildArtifactsForNode(node: OutcomeNode, plan: OutcomePlan): ArtifactRef[] {
  switch (node.kind) {
    case 'research':
      return [referenceArtifact(node, plan), manifestArtifact(node, plan)]
    case 'outline':
      return [outlineArtifact(node, plan)]
    case 'writing':
      return [writingArtifact(node, plan)]
    case 'slides':
      return [slidesArtifact(node, plan)]
    default:
      return []
  }
}
