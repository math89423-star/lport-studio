<!-- /agent 输入框：contenteditable 自由文本 + 内联 @图片N 原子丸子。
     输入 @ 唤起本轮已上传图片候选，选中后插入带缩略图的丸子；
     序列化成纯文本 token 交给后端，后端按同一顺序映射到 attachment_ids。 -->
<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import type { StewardAttachment } from '@/core/api/steward'

const props = withDefaults(defineProps<{
  modelValue: string
  images: StewardAttachment[]
  disabled?: boolean
  placeholder?: string
}>(), {
  disabled: false,
  placeholder: '',
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'send'): void
}>()

const editor = ref<HTMLDivElement | null>(null)
const mentionOpen = ref(false)
const mentionFilter = ref('')
const mentionIndex = ref(0)
const hasContent = ref(false)

const PILL_STYLE =
  'display:inline-flex;align-items:center;gap:4px;height:1.45em;max-height:1.45em;' +
  'padding:0 8px 0 3px;margin:0 2px;border-radius:6px;vertical-align:-0.28em;' +
  'font-size:.9em;line-height:1.3;white-space:nowrap;font-weight:600;' +
  'background:rgba(53,221,203,.13);color:#6ee9dc;border:1px solid rgba(53,221,203,.22);'
const PILL_IMG_STYLE =
  'width:1.18em;height:1.18em;max-width:1.18em;max-height:1.18em;flex:none;' +
  'object-fit:cover;border-radius:4px;'

const imageAttachments = computed(() => props.images.filter((item) => item.kind === 'image'))

const candidates = computed(() => {
  const q = mentionFilter.value.trim().toLowerCase()
  return imageAttachments.value
    .map((attachment, index) => ({
      token: `@图片${index + 1}`,
      attachment,
      filename: attachment.filename,
    }))
    .filter((item) => !q || item.token.toLowerCase().includes(q) || item.filename.toLowerCase().includes(q))
})

function attachmentIndex(id: number): number {
  return imageAttachments.value.findIndex((item) => item.id === id)
}

function pillNode(attachment: StewardAttachment): HTMLSpanElement | null {
  const index = attachmentIndex(attachment.id)
  if (index < 0) return null
  const token = `@图片${index + 1}`
  const span = document.createElement('span')
  span.className = 'agent-inline-pill'
  span.contentEditable = 'false'
  span.dataset.attachmentId = String(attachment.id)
  span.dataset.name = token
  span.setAttribute('style', PILL_STYLE)
  if (attachment.url) {
    const img = document.createElement('img')
    img.src = attachment.url
    img.alt = ''
    img.draggable = false
    img.contentEditable = 'false'
    img.setAttribute('style', PILL_IMG_STYLE)
    span.appendChild(img)
  }
  span.appendChild(document.createTextNode(token))
  return span
}

/** 编辑器 DOM → 纯文本：丸子还原成 token，BR 还原成换行。 */
function serializeNode(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent || ''
  if (node.nodeName === 'BR') return '\n'
  if (node instanceof HTMLElement) {
    if (node.classList.contains('agent-inline-pill')) return node.dataset.name || ''
    let text = ''
    node.childNodes.forEach((child) => { text += serializeNode(child) })
    if (node.nodeName === 'DIV' || node.nodeName === 'P') return text + '\n'
    return text
  }
  return ''
}

function readText(): string {
  const el = editor.value
  if (!el) return props.modelValue
  let text = ''
  el.childNodes.forEach((child) => { text += serializeNode(child) })
  return text.replace(/\n+$/, '')
}

/** 纯文本 → 编辑器 DOM：@图片N 还原成丸子，未知 token 保留普通文本。 */
function renderText(text: string) {
  const el = editor.value
  if (!el) return
  el.innerHTML = ''
  const frag = document.createDocumentFragment()
  text.split('\n').forEach((line, lineIndex) => {
    if (lineIndex > 0) frag.appendChild(document.createElement('br'))
    line.split(/(@图片\d+)/g).forEach((part) => {
      if (!part) return
      const match = part.match(/^@图片(\d+)$/)
      const attachment = match ? imageAttachments.value[Number(match[1]) - 1] : null
      const pill = attachment ? pillNode(attachment) : null
      if (pill) frag.appendChild(pill)
      else frag.appendChild(document.createTextNode(part))
    })
  })
  if (!frag.hasChildNodes()) frag.appendChild(document.createElement('br'))
  el.appendChild(frag)
}

function emitValue() {
  const value = readText()
  hasContent.value = value.trim().length > 0
  emit('update:modelValue', value)
}

function autoGrow() {
  const el = editor.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(Math.max(el.scrollHeight, 66), 220)}px`
}

watch(() => props.modelValue, (value) => {
  const el = editor.value
  if (!el) return
  if (readText() === value) return
  renderText(value)
  hasContent.value = value.trim().length > 0
  nextTick(autoGrow)
})

// 移除图片后，已经插入的丸子要同步删除；其余丸子按剩余图片重新编号。
watch(() => imageAttachments.value.map((item) => item.id).join('|'), () => {
  const el = editor.value
  if (!el) return
  let changed = false
  el.querySelectorAll<HTMLElement>('.agent-inline-pill').forEach((pill) => {
    const attachmentId = Number(pill.dataset.attachmentId || 0)
    const index = attachmentIndex(attachmentId)
    if (index < 0) {
      pill.remove()
      changed = true
      return
    }
    const token = `@图片${index + 1}`
    if (pill.dataset.name !== token) {
      pill.dataset.name = token
      if (pill.lastChild) pill.lastChild.textContent = token
      changed = true
    }
  })
  if (changed) emitValue()
  if (!imageAttachments.value.length) mentionOpen.value = false
  nextTick(autoGrow)
})

function insertNodesAtCaret(nodes: Node[]) {
  const el = editor.value
  if (!el || props.disabled) return
  el.focus()
  const selection = window.getSelection()
  let range: Range
  if (selection && selection.rangeCount && el.contains(selection.getRangeAt(0).startContainer)) {
    range = selection.getRangeAt(0)
  } else {
    range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
  }
  const before = range.cloneRange()
  before.selectNodeContents(el)
  before.setEnd(range.startContainer, range.startOffset)
  const needLeadingSpace = !!before.toString() && !/\s$/.test(before.toString())
  range.deleteContents()
  const frag = document.createDocumentFragment()
  if (needLeadingSpace) frag.appendChild(document.createTextNode(' '))
  nodes.forEach((node) => frag.appendChild(node))
  const lastNode = frag.lastChild as Node | null
  range.insertNode(frag)
  const after = document.createRange()
  if (lastNode && lastNode.parentNode) after.setStartAfter(lastNode)
  else after.selectNodeContents(el)
  after.collapse(false)
  selection?.removeAllRanges()
  selection?.addRange(after)
  emitValue()
  nextTick(autoGrow)
}

/** 光标前的 @xxx 待补全：返回过滤词 + 待删选区。 */
function getAtQuery(): { filter: string; del: Range } | null {
  const selection = window.getSelection()
  const el = editor.value
  if (!selection || !selection.rangeCount || !el) return null
  const range = selection.getRangeAt(0)
  if (!range.collapsed || !el.contains(range.startContainer)) return null
  let node: Node | null = range.startContainer
  let offset = range.startOffset
  if (node.nodeType !== Node.TEXT_NODE) {
    const previous = offset > 0 ? node.childNodes[offset - 1] : null
    if (!previous || previous.nodeType !== Node.TEXT_NODE) return null
    node = previous
    offset = (previous.textContent || '').length
  }
  const match = ((node.textContent || '').slice(0, offset)).match(/@([\w\u4e00-\u9fa5\-._]*)$/)
  if (!match) return null
  const del = document.createRange()
  del.setStart(node, offset - match[0].length)
  del.setEnd(node, offset)
  return { filter: match[1], del }
}

function updateMention() {
  const query = getAtQuery()
  if (!query || !candidates.value.length) {
    mentionOpen.value = false
    return
  }
  mentionFilter.value = query.filter
  mentionIndex.value = 0
  mentionOpen.value = true
}

function applyMention(candidate: { token: string; attachment: StewardAttachment }) {
  const el = editor.value
  const query = getAtQuery()
  if (!el || !query) {
    mentionOpen.value = false
    return
  }
  el.focus()
  const selection = window.getSelection()
  selection?.removeAllRanges()
  selection?.addRange(query.del)
  const frag = document.createDocumentFragment()
  const pill = pillNode(candidate.attachment)
  if (pill) frag.appendChild(pill)
  else frag.appendChild(document.createTextNode(candidate.token))
  frag.appendChild(document.createTextNode(' '))
  const lastNode = frag.lastChild as Node | null
  query.del.deleteContents()
  query.del.insertNode(frag)
  const after = document.createRange()
  if (lastNode && lastNode.parentNode) after.setStartAfter(lastNode)
  else after.selectNodeContents(el)
  after.collapse(false)
  selection?.removeAllRanges()
  selection?.addRange(after)
  emitValue()
  mentionOpen.value = false
  nextTick(autoGrow)
}

function onInput() {
  emitValue()
  updateMention()
  nextTick(autoGrow)
}

function onKeydown(event: KeyboardEvent) {
  if (mentionOpen.value && candidates.value.length) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      mentionIndex.value = (mentionIndex.value + 1) % candidates.value.length
      return
    }
    if (event.key === 'ArrowUp') {
      event.preventDefault()
      mentionIndex.value = (mentionIndex.value - 1 + candidates.value.length) % candidates.value.length
      return
    }
    if (event.key === 'Enter' || event.key === 'Tab') {
      event.preventDefault()
      const candidate = candidates.value[mentionIndex.value]
      if (candidate) applyMention(candidate)
      return
    }
    if (event.key === 'Escape') {
      event.preventDefault()
      mentionOpen.value = false
      return
    }
  }
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    if (!props.disabled) emit('send')
  }
}

/** 粘贴只收纯文本，避免外部 HTML 冲掉丸子结构。 */
function onPaste(event: ClipboardEvent) {
  event.preventDefault()
  const text = event.clipboardData?.getData('text/plain') || ''
  if (text) insertNodesAtCaret([document.createTextNode(text)])
}

function focus() {
  editor.value?.focus()
}

/** 外部点缩略图时，把对应图片 token 插到当前光标处。 */
function insertImageToken(attachmentId: number) {
  const attachment = imageAttachments.value.find((item) => item.id === attachmentId)
  if (!attachment) return
  const pill = pillNode(attachment)
  if (pill) insertNodesAtCaret([pill, document.createTextNode(' ')])
}

onMounted(() => {
  renderText(props.modelValue)
  hasContent.value = props.modelValue.trim().length > 0
  nextTick(autoGrow)
})

defineExpose({ focus, insertImageToken })
</script>

<template>
  <div class="agent-composer-editor-shell">
    <div
      ref="editor"
      class="agent-inline-editor"
      :contenteditable="disabled ? 'false' : 'true'"
      role="textbox"
      aria-multiline="true"
      aria-label="给资源管家的消息"
      :aria-disabled="disabled"
      :data-placeholder="placeholder"
      @input="onInput"
      @keydown="onKeydown"
      @keyup="updateMention"
      @click="updateMention"
      @focus="updateMention"
      @blur="mentionOpen = false"
      @paste="onPaste"
    />
    <div v-if="!hasContent" class="agent-inline-placeholder" aria-hidden="true">{{ placeholder }}</div>
    <div v-if="mentionOpen && candidates.length" class="agent-mention-popup">
      <div class="agent-mention-title">本轮图片</div>
      <button
        v-for="(candidate, index) in candidates"
        :key="candidate.attachment.id"
        type="button"
        class="agent-mention-item"
        :class="{ active: index === mentionIndex }"
        @mousedown.prevent="applyMention(candidate)"
      >
        <img v-if="candidate.attachment.url" :src="candidate.attachment.url" class="agent-mention-thumb" alt="" />
        <span v-else class="agent-mention-thumb agent-mention-thumb-empty">图</span>
        <span class="agent-mention-token">{{ candidate.token }}</span>
        <span class="agent-mention-name">{{ candidate.filename }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.agent-composer-editor-shell {
  position: relative;
  width: 100%;
}
.agent-inline-editor {
  width: 100%;
  min-height: 66px;
  max-height: 220px;
  box-sizing: border-box;
  overflow-y: auto;
  padding: 17px 20px 8px;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--color-text-primary);
  font-family: var(--font-family-sans);
  font-size: 14.5px;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  scrollbar-width: none;
}
.agent-inline-editor::-webkit-scrollbar { display: none; }
.agent-inline-editor[aria-disabled='true'] { opacity: 0.65; cursor: default; }
.agent-inline-placeholder {
  position: absolute;
  top: 17px;
  left: 20px;
  right: 20px;
  color: rgba(228, 241, 238, 0.32);
  font-family: var(--font-family-sans);
  font-size: 14.5px;
  line-height: 1.7;
  pointer-events: none;
}
.agent-mention-popup {
  position: absolute;
  left: 12px;
  bottom: calc(100% + 8px);
  z-index: 60;
  width: min(360px, calc(100vw - 48px));
  max-height: 280px;
  overflow-y: auto;
  padding: 6px;
  border: 1px solid rgba(53, 221, 203, 0.22);
  border-radius: 10px;
  background: rgba(15, 22, 21, 0.98);
  box-shadow: 0 18px 46px rgba(0, 0, 0, 0.55);
  backdrop-filter: blur(12px);
}
.agent-mention-title {
  padding: 3px 8px 7px;
  color: var(--steward-faint);
  font-family: var(--font-family-mono);
  font-size: 8.5px;
  letter-spacing: 0.12em;
}
.agent-mention-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 6px 8px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--steward-muted);
  text-align: left;
  cursor: pointer;
}
.agent-mention-item:hover,
.agent-mention-item.active { background: rgba(53, 221, 203, 0.09); }
.agent-mention-thumb {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  object-fit: cover;
}
.agent-mention-thumb-empty {
  display: grid;
  place-items: center;
  color: var(--steward-teal);
  font-size: 11px;
  background: rgba(20, 184, 166, 0.08);
}
.agent-mention-token {
  flex: 0 0 auto;
  color: var(--steward-teal);
  font-family: var(--font-family-mono);
  font-size: 10px;
  font-weight: 600;
}
.agent-mention-name {
  min-width: 0;
  overflow: hidden;
  color: var(--steward-faint);
  font-size: 10px;
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
