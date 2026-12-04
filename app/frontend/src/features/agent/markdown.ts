// features/agent/markdown.ts
// Steward 专用 Markdown 渲染：代码块工具栏/复制、表格容器、语法高亮、图片与引用。
// 安全边界：markdown-it 关闭 raw HTML，最终再经 DOMPurify 白名单清洗。

import MarkdownIt from 'markdown-it'
import type Token from 'markdown-it/lib/token.mjs'
import DOMPurify from 'dompurify'

type RendererRule = (tokens: Token[], idx: number) => string

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  typographer: false,
})

const defaultLinkOpen = md.renderer.rules.link_open
md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  tokens[idx].attrSet('target', '_blank')
  tokens[idx].attrSet('rel', 'noopener noreferrer')
  return defaultLinkOpen
    ? defaultLinkOpen(tokens, idx, options, env, self)
    : self.renderToken(tokens, idx, options)
}

const defaultImage = md.renderer.rules.image
md.renderer.rules.image = (tokens, idx, options, env, self) => {
  tokens[idx].attrSet('class', 'md-img')
  tokens[idx].attrSet('loading', 'lazy')
  return defaultImage
    ? defaultImage(tokens, idx, options, env, self)
    : self.renderToken(tokens, idx, options)
}

// 表格外包一层可横向滚动的容器，避免窄屏把整段正文顶出去。
md.renderer.rules.table_open = () => '<div class="md-table-wrap"><table>'
md.renderer.rules.table_close = () => '</table></div>'

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

const CODE_LANG_ALIASES: Record<string, string> = {
  js: 'js', javascript: 'js', jsx: 'js', mjs: 'js',
  ts: 'ts', typescript: 'ts', tsx: 'ts',
  py: 'py', python: 'py',
  sh: 'sh', bash: 'sh', shell: 'sh', zsh: 'sh',
  json: 'json', jsonc: 'json',
  css: 'css', scss: 'css', less: 'css',
  html: 'html', htm: 'html', xml: 'html', svg: 'html',
  yaml: 'yaml', yml: 'yaml', toml: 'yaml',
  sql: 'sql',
}

const CODE_KEYWORDS: Record<string, Set<string>> = {
  js: new Set(('await async break case catch class const continue debugger default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while with yield interface type enum implements readonly public private protected as satisfies keyof infer declare namespace module require').split(' ')),
  ts: new Set(('abstract any as asserts async await break case catch class const constructor continue declare default delete do else enum export extends false finally for from function get if implements import in infer instanceof interface is keyof let module namespace never new null number object of override private protected public readonly require return set static string super switch symbol this throw true try type typeof undefined unique unknown var void while with yield').split(' ')),
  py: new Set(('and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield match case').split(' ')),
  sh: new Set(('case do done elif else esac fi for function if in select then until while export local readonly source echo cd printf return exit set unset').split(' ')),
  json: new Set('true false null'.split(' ')),
  yaml: new Set('true false null yes no on off'.split(' ')),
  sql: new Set(('select from where and or not join left right inner outer on as group by order having limit offset insert into values update set delete create table alter drop index view union all distinct case when then else end null true false').split(' ')),
}

const HASH_COMMENT_LANGS = new Set(['py', 'sh', 'yaml'])
const SLASH_COMMENT_LANGS = new Set(['js', 'ts', 'css', 'json', 'sql'])
const ATTR_LANGS = new Set(['css', 'yaml'])

function normalizeCodeLang(raw: string): string {
  const key = String(raw || '').trim().toLowerCase().replace(/^language-/, '')
  return CODE_LANG_ALIASES[key] || (key ? 'text' : '')
}

function codeLabel(raw: string): string {
  const key = normalizeCodeLang(raw)
  if (!key || key === 'text') return 'CODE'
  return key === 'py' ? 'PY' : key === 'sh' ? 'SH' : key.toUpperCase()
}

function highlightCode(raw: string, rawLang: string): string {
  const lang = normalizeCodeLang(rawLang)
  if (!lang || lang === 'text') return escapeHtml(raw)
  const keywords = CODE_KEYWORDS[lang] || new Set<string>()
  const commentParts: string[] = []
  if (SLASH_COMMENT_LANGS.has(lang)) commentParts.push('//[^\\n]*|\\/\\*[\\s\\S]*?\\*\\/')
  if (HASH_COMMENT_LANGS.has(lang)) commentParts.push('#[^\\n]*')
  if (lang === 'sql') commentParts.push('--[^\\n]*')
  const comment = commentParts.length ? commentParts.join('|') : '^NO_MATCH_$'
  const src = String(raw || '')
  const re = new RegExp(
    `(${comment})|("""[\\s\\S]*?"""|'''[\\s\\S]*?'''|"(?:\\\\.|[^"\\\\\\n])*"|'(?:\\\\.|[^'\\\\\\n])*'|\\x60(?:\\\\.|[^\\x60\\\\])*\\x60)|(\\b(?:0[xX][0-9a-fA-F]+|\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?)\\b)|([A-Za-z_$][\\w$]*)|([{}()\\[\\];,.=+\\-*/<>!&|?:]+)`,
    'g',
  )
  let out = ''
  let last = 0
  let match: RegExpExecArray | null
  while ((match = re.exec(src))) {
    if (match.index > last) out += escapeHtml(src.slice(last, match.index))
    const token = match[0]
    if (match[1]) {
      out += `<span class="tok-com">${escapeHtml(token)}</span>`
    } else if (match[2]) {
      out += `<span class="tok-str">${escapeHtml(token)}</span>`
    } else if (match[3]) {
      out += `<span class="tok-num">${escapeHtml(token)}</span>`
    } else if (match[4]) {
      const after = src.slice(match.index + token.length).match(/^\s*(.)/)?.[1] || ''
      let cls = ''
      if (keywords.has(token.toLowerCase())) cls = 'tok-kw'
      else if (ATTR_LANGS.has(lang) && after === ':') cls = 'tok-attr'
      else if (after === '(') cls = 'tok-fn'
      out += cls ? `<span class="${cls}">${escapeHtml(token)}</span>` : escapeHtml(token)
    } else {
      out += `<span class="tok-punc">${escapeHtml(token)}</span>`
    }
    last = match.index + token.length
  }
  out += escapeHtml(src.slice(last))
  return out
}

function codeBlockHtml(raw: string, lang: string): string {
  return [
    '<div class="md-code-wrap">',
    '<div class="md-code-head">',
    `<span class="md-code-lang">${escapeHtml(codeLabel(lang))}</span>`,
    '<button class="md-copy" type="button" title="复制代码块" aria-label="复制代码块">复制</button>',
    '</div>',
    `<pre><code>${highlightCode(raw, lang)}</code></pre>`,
    '</div>',
  ].join('')
}

const fenceRule: RendererRule = (tokens, idx) => {
  const token = tokens[idx]
  const lang = token.info.trim().split(/\s+/)[0] || ''
  return codeBlockHtml(token.content, lang)
}

md.renderer.rules.fence = fenceRule
md.renderer.rules.code_block = fenceRule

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
  'img',
  'button',
]

const ALLOWED_ATTR = [
  'href', 'target', 'rel', 'class',
  'src', 'alt', 'loading',
  'title', 'type', 'aria-label',
]

export function renderStewardMarkdown(text: string): string {
  if (!text) return ''
  const raw = md.render(text)
  return DOMPurify.sanitize(raw, {
    ALLOWED_TAGS,
    ALLOWED_ATTR,
  })
}
