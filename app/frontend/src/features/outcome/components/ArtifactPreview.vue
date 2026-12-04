<!-- features/outcome/components/ArtifactPreview.vue — 成果预览；真实执行器接入后替换为文件预览/下载 -->
<template>
  <Teleport to="body">
    <Transition name="preview-fade">
      <div v-if="artifact" class="preview-overlay" role="presentation" @click.self="emit('close')">
        <section class="preview-panel" role="dialog" aria-modal="true" :aria-label="`预览 ${artifact.name}`">
          <header class="preview-head">
            <div class="preview-title">
              <span class="preview-icon">
                <Presentation v-if="artifact.kind === 'pptx'" :size="17" />
                <Library v-else-if="artifact.kind === 'pdf-set'" :size="17" />
                <Braces v-else-if="artifact.kind === 'json'" :size="17" />
                <FileText v-else :size="17" />
              </span>
              <div>
                <div class="preview-kicker">成果预览 <span>演示数据</span></div>
                <h2>{{ artifact.name }}</h2>
              </div>
            </div>
            <div class="preview-meta">
              <span>{{ artifact.meta }}</span>
              <span>{{ artifact.sizeLabel }}</span>
            </div>
            <button ref="closeBtn" class="close-btn" type="button" aria-label="关闭预览" @click="emit('close')">
              <X :size="17" />
            </button>
          </header>

          <div class="preview-body">
            <template v-if="artifact.preview.kind === 'references'">
              <div class="ref-summary">
                <span class="ref-count">{{ artifact.preview.items.length }} 篇</span>
                <span class="ref-check"><CheckCircle2 :size="13" />全部完成 PDF + 元数据核验</span>
                <span class="ref-note">{{ artifact.preview.note }}</span>
              </div>
              <div class="ref-list">
                <article v-for="(item, index) in artifact.preview.items" :key="item.id" class="ref-row">
                  <span class="ref-index">{{ String(index + 1).padStart(2, '0') }}</span>
                  <div class="ref-main">
                    <strong>{{ item.title }}</strong>
                    <span>{{ item.authors }} · {{ item.year }} · {{ item.source }}</span>
                  </div>
                  <span class="ref-badge pdf">PDF</span>
                  <span class="ref-badge verified"><Check :size="10" />已核验</span>
                </article>
              </div>
            </template>

            <template v-else-if="artifact.preview.kind === 'document'">
              <div class="doc-toolbar">
                <span class="doc-pill">{{ artifact.preview.subtitle }}</span>
                <span v-for="meta in artifact.preview.meta" :key="meta" class="doc-pill muted">{{ meta }}</span>
              </div>
              <article class="paper">
                <h1>{{ artifact.preview.title }}</h1>
                <div class="paper-meta">演示稿件 · 正式文件由执行器回传</div>
                <div class="abstract">
                  <span class="paper-label">摘要</span>
                  <p>{{ artifact.preview.abstract }}</p>
                </div>
                <section v-for="section in paperSections" :key="section.heading" class="paper-section">
                  <h3>{{ section.heading }}</h3>
                  <p>{{ section.body }}</p>
                </section>
                <div class="paper-cite">
                  <span class="paper-label">引用</span>
                  <span>{{ artifact.preview.citationCount }} 条引用已映射到核验清单</span>
                </div>
              </article>
            </template>

            <template v-else-if="artifact.preview.kind === 'slides'">
              <div class="slides-head">
                <div>
                  <h1>{{ artifact.preview.title }}</h1>
                  <p>{{ artifact.preview.subtitle }}</p>
                </div>
                <span class="slide-count">{{ artifact.preview.slides.length }} 页</span>
              </div>
              <div class="slides-grid">
                <article v-for="(slide, index) in artifact.preview.slides" :key="`${slide.title}-${index}`" class="slide-card">
                  <div class="slide-number">{{ String(index + 1).padStart(2, '0') }}</div>
                  <h3>{{ slide.title }}</h3>
                  <ul>
                    <li v-for="bullet in slide.bullets" :key="bullet">{{ bullet }}</li>
                  </ul>
                  <div class="slide-foot">16:9 · 可编辑</div>
                </article>
              </div>
            </template>

            <template v-else-if="artifact.preview.kind === 'manifest'">
              <pre class="manifest">{{ JSON.stringify(artifact.preview.data, null, 2) }}</pre>
            </template>
          </div>

          <footer class="preview-foot">
            <span><Info :size="12" />当前为交互演示数据；接入执行器后展示真实文件与下载入口。</span>
            <button class="ghost-btn" type="button" @click="emit('close')">关闭</button>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import {
  Braces,
  Check,
  CheckCircle2,
  FileText,
  Info,
  Library,
  Presentation,
  X,
} from 'lucide-vue-next'
import type { ArtifactRef } from '../types'

defineOptions({ name: 'ArtifactPreview' })

const props = defineProps<{ artifact: ArtifactRef | null }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const paperSections = computed(() => {
  const preview = props.artifact?.preview
  if (!preview || preview.kind !== 'document') return []
  return preview.sections.filter(section => section.heading !== '摘要')
})

const closeBtn = ref<HTMLButtonElement | null>(null)
let previousOverflow = ''

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.artifact) emit('close')
}

watch(
  () => props.artifact,
  artifact => {
    if (artifact) {
      previousOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      window.addEventListener('keydown', onKeydown)
      nextTick(() => closeBtn.value?.focus())
    } else {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', onKeydown)
    }
  },
)

onUnmounted(() => {
  document.body.style.overflow = previousOverflow
  window.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.preview-overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-modal);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: var(--color-bg-overlay);
  backdrop-filter: blur(var(--blur-md));
}
.preview-panel {
  display: flex;
  flex-direction: column;
  width: min(980px, 94vw);
  max-height: 86vh;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: 16px;
  background: var(--color-bg-panel);
  box-shadow: var(--shadow-xl);
}
.preview-head {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  flex: none;
}
.preview-title { display: flex; align-items: center; gap: 9px; min-width: 0; }
.preview-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: var(--color-primary-soft);
  color: var(--color-primary-400);
  flex: none;
}
.preview-kicker {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-quaternary);
  font-size: 9.5px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.preview-kicker span {
  padding: 1px 5px;
  border-radius: 999px;
  background: var(--color-status-warning-soft);
  color: var(--color-warning-400);
  font-size: 9px;
  letter-spacing: 0;
  text-transform: none;
}
.preview-head h2 {
  margin: 2px 0 0;
  color: var(--color-text-primary);
  font-size: 15px;
  line-height: 1.3;
}
.preview-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-left: auto;
  color: var(--color-text-quaternary);
  font-size: 10.5px;
  white-space: nowrap;
}
.preview-meta span + span::before { content: '·'; margin-right: 7px; }
.close-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  flex: none;
  border-radius: 7px;
  color: var(--color-text-tertiary);
}
.close-btn:hover { color: var(--color-text-primary); background: var(--color-interact-hover); }

.preview-body {
  overflow: auto;
  padding: 16px;
  background: var(--color-bg-canvas);
}
.preview-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  border-top: 1px solid var(--color-border-subtle);
  flex: none;
  color: var(--color-text-quaternary);
  font-size: 10.5px;
}
.preview-foot span { display: inline-flex; align-items: center; gap: 5px; }
.ghost-btn {
  height: 29px;
  padding: 0 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  color: var(--color-text-secondary);
  background: transparent;
  font-size: 11px;
}
.ghost-btn:hover { border-color: var(--color-primary-border); color: var(--color-primary-300); }

.ref-summary {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
  margin-bottom: 12px;
}
.ref-count {
  color: var(--color-text-primary);
  font-family: var(--font-family-mono);
  font-size: 20px;
}
.ref-check {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--color-success-400);
  font-size: 11px;
}
.ref-note { color: var(--color-text-quaternary); font-size: 10.5px; }
.ref-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ref-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  background: var(--color-bg-panel);
}
.ref-index { color: var(--color-text-quaternary); font-family: var(--font-family-mono); font-size: 10px; flex: none; }
.ref-main { display: flex; flex-direction: column; min-width: 0; flex: 1; gap: 2px; }
.ref-main strong { color: var(--color-text-primary); font-size: 11.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ref-main span { color: var(--color-text-quaternary); font-size: 10px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ref-badge {
  flex: none;
  padding: 2px 6px;
  border-radius: 999px;
  font-size: 9.5px;
}
.ref-badge.pdf { background: var(--color-status-error-soft); color: var(--color-error-300); font-family: var(--font-family-mono); }
.ref-badge.verified { display: inline-flex; align-items: center; gap: 2px; background: var(--color-status-success-soft); color: var(--color-success-400); }

.doc-toolbar { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.doc-pill {
  padding: 3px 7px;
  border-radius: 5px;
  background: var(--color-primary-soft);
  color: var(--color-primary-300);
  font-size: 10px;
}
.doc-pill.muted { background: var(--color-bg-panel-soft); color: var(--color-text-tertiary); }
.paper {
  max-width: 760px;
  margin: 0 auto;
  padding: 34px 44px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: #f7f6f1;
  color: #222;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.18);
}
.paper h1 { margin: 0 0 5px; font-size: 22px; line-height: 1.4; text-align: center; color: #151515; }
.paper-meta { text-align: center; color: #777; font-size: 10px; }
.abstract { margin-top: 22px; padding: 12px 14px; border-left: 3px solid #2dd4bf; background: #eeeee8; }
.paper-label { display: block; margin-bottom: 5px; color: #555; font-size: 10px; font-weight: 700; letter-spacing: 0.1em; }
.abstract p { margin: 0; color: #333; font-size: 11.5px; line-height: 1.8; }
.paper-section { margin-top: 18px; }
.paper-section h3 { margin: 0 0 6px; color: #222; font-size: 13px; }
.paper-section p { margin: 0; color: #444; font-size: 11.5px; line-height: 1.85; }
.paper-cite { display: flex; align-items: center; gap: 8px; margin-top: 24px; padding-top: 12px; border-top: 1px solid #ddd; color: #666; font-size: 10.5px; }
.paper-cite .paper-label { margin: 0; }

.slides-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 12px; }
.slides-head h1 { margin: 0; color: var(--color-text-primary); font-size: 18px; }
.slides-head p { margin: 4px 0 0; color: var(--color-text-quaternary); font-size: 10.5px; }
.slide-count { flex: none; padding: 3px 8px; border-radius: 999px; background: var(--color-primary-soft); color: var(--color-primary-300); font-family: var(--font-family-mono); font-size: 10px; }
.slides-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; }
.slide-card {
  min-width: 0;
  min-height: 130px;
  padding: 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 7px;
  background: var(--color-bg-panel);
}
.slide-number { color: var(--color-primary-400); font-family: var(--font-family-mono); font-size: 9px; }
.slide-card h3 { margin: 6px 0 5px; color: var(--color-text-primary); font-size: 12px; line-height: 1.3; }
.slide-card ul { margin: 0; padding-left: 13px; color: var(--color-text-tertiary); font-size: 9.5px; line-height: 1.5; }
.slide-card li + li { margin-top: 2px; }
.slide-foot { margin-top: 8px; color: var(--color-text-quaternary); font-size: 8.5px; }

.manifest {
  margin: 0;
  padding: 14px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  background: var(--color-bg-panel-soft);
  color: var(--color-primary-200);
  font-family: var(--font-family-mono);
  font-size: 11px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.preview-fade-enter-active,
.preview-fade-leave-active { transition: opacity var(--transition-fast); }
.preview-fade-enter-from,
.preview-fade-leave-to { opacity: 0; }

@media (max-width: 900px) {
  .preview-overlay { padding: 12px; }
  .preview-panel { max-height: 92vh; }
  .preview-head { align-items: flex-start; flex-wrap: wrap; }
  .preview-meta { order: 3; width: 100%; margin-left: 43px; flex-wrap: wrap; }
  .paper { padding: 24px 20px; }
  .slides-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 560px) {
  .preview-overlay { padding: 0; }
  .preview-panel { width: 100vw; max-height: 100vh; height: 100vh; border-radius: 0; border: 0; }
  .preview-body { padding: 12px; }
  .preview-foot { align-items: flex-start; flex-direction: column; }
  .slides-grid { grid-template-columns: 1fr; }
  .ref-row { align-items: flex-start; flex-wrap: wrap; }
  .ref-main { flex-basis: calc(100% - 30px); }
  .ref-badge { margin-left: 22px; }
}
@media (prefers-reduced-motion: reduce) {
  .preview-fade-enter-active,
  .preview-fade-leave-active { transition: none; }
}
</style>
