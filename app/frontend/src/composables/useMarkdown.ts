// composables/useMarkdown.ts — Markdown 安全渲染 (markdown-it + DOMPurify)
//
// 使用: import { renderMarkdown } from '@/composables/useMarkdown'
//       <div v-html="renderMarkdown(content)" class="markdown-body" />
//
// 安全策略:
// - markdown-it: html=false (禁止原始 HTML 注入), linkify=true
// - DOMPurify: 白名单标签/属性, 剥离 script/事件处理
// - 链接强制 target="_blank" rel="noopener noreferrer"
//
// 支持语法:
// 标题(h1-h6) / 加粗/斜体 / 有序无序列表 / 行内代码+代码块 /
// 表格 / 链接 / 引用 / 删除线 / 分隔线

import MarkdownIt from 'markdown-it'
import type Token from 'markdown-it/lib/token.mjs'
import DOMPurify from 'dompurify'

// ── markdown-it 实例: 禁止 HTML, 自动识别链接, 换行转 <br> ──
const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  typographer: false,
})

type Renderer = ReturnType<typeof md.renderer.renderToken> extends (tokens: Token[], idx: number, options: any, env?: any, self?: any) => string ? any : any

// ── 链接默认新窗口 + noopener ──
const defaultLinkRender =
  md.renderer.rules.link_open ||
  function (tokens: Token[], idx: number, options: any, _env: any, self: any): string {
    return self.renderToken(tokens, idx, options)
  }

md.renderer.rules.link_open = function (tokens: Token[], idx: number, options: any, env: any, self: any): string {
  tokens[idx].attrSet('target', '_blank')
  tokens[idx].attrSet('rel', 'noopener noreferrer')
  return defaultLinkRender(tokens, idx, options, env, self)
}

// ── DOMPurify 允许标签白名单 ──
const ALLOWED_TAGS = [
  'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
  'p', 'br', 'hr',
  'strong', 'em', 'b', 'i', 'del', 'sup', 'sub',
  'ul', 'ol', 'li',
  'code', 'pre',
  'a',
  'table', 'thead', 'tbody', 'tr', 'th', 'td',
  'blockquote',
  'span', 'div',
]

const ALLOWED_ATTR = ['href', 'target', 'rel', 'class']

/**
 * 将 Markdown 文本渲染为安全的 HTML 字符串。
 * - 仅渲染 assistant 消息
 * - user 消息保持纯文本
 */
export function renderMarkdown(text: string): string {
  if (!text) return ''
  const raw = md.render(text)
  return DOMPurify.sanitize(raw, {
    ALLOWED_TAGS,
    ALLOWED_ATTR,
  })
}
