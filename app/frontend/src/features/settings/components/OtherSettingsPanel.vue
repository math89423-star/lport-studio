<template>
  <div class="other-settings space-y-10">
    <!-- ════════════════════════════════════════ -->
    <!-- 外观设置 -->
    <!-- ════════════════════════════════════════ -->
    <AppearanceConfigPanel />

    <!-- ════════════════════════════════════════ -->
    <!-- 联网搜索代理 -->
    <!-- ════════════════════════════════════════ -->
    <section class="proxy-section">
      <h3 class="section-title">联网搜索代理</h3>
      <p class="section-desc">
        开启后 AI 助手通过 SearXNG 聚合搜索（Google/Wikipedia 等国际网站）。
        关闭则 DuckDuckGo 直连（仅 Bing 等国内可访问来源）。
      </p>

      <div class="proxy-card mt-4 p-5 rounded-lg border">
        <div class="flex items-center justify-between">
          <div>
            <div class="text-sm font-bold proxy-label">启用代理</div>
          </div>
          <label class="relative inline-flex items-center cursor-pointer">
            <input
              v-model="searchProxyEnabled"
              type="checkbox"
              class="sr-only peer"
              :disabled="searchSaving"
              @change="handleSearchProxyToggle"
            />
            <div
              class="w-11 h-6 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border after:rounded-full after:h-5 after:w-5 after:transition-all"
              :style="{ background: searchProxyEnabled ? 'var(--color-brand-primary)' : 'var(--color-bg-tertiary)' }"
            ></div>
          </label>
        </div>
        <div v-if="searchProxyEnabled" class="mt-4">
          <label class="text-xs font-bold proxy-field-label">SearXNG 上游代理地址（修改后自动重启容器生效）</label>
          <div class="flex gap-2 mt-1">
            <input
              v-model="searchProxyUrl"
              type="text"
              placeholder="http://127.0.0.1:7890"
              class="flex-1 px-3 py-1.5 text-xs rounded input-base focus:outline-hidden"
              @blur="handleSearchProxySave"
            />
            <button
              @click="handleSearchProxySave"
              :disabled="searchSaving"
              class="px-3 py-1.5 text-xs font-bold rounded proxy-save-btn"
            >{{ searchSaving ? '保存中...' : '保存' }}</button>
          </div>
        </div>
      </div>
    </section>

    <!-- ════════════════════════════════════════ -->
    <!-- VLM 图片解析 -->
    <!-- ════════════════════════════════════════ -->
    <section class="proxy-section">
      <h3 class="section-title">VLM 图片解析</h3>
      <p class="section-desc">
        开启后，在管线对话中上传图片时自动调用 VLM 将图片解析为文字描述，
        LLM 读取描述而非原图，提升理解准确度。
      </p>

      <div class="proxy-card mt-4 p-5 rounded-lg border">
        <div class="flex items-center justify-between">
          <div>
            <div class="text-sm font-bold proxy-label">启用 VLM 图片解析</div>
            <div class="text-xs mt-1" style="color: var(--color-text-tertiary);">
              全局生效，所有会话统一使用此设置
            </div>
          </div>
          <label class="relative inline-flex items-center cursor-pointer">
            <input
              v-model="vlmEnabled"
              type="checkbox"
              class="sr-only peer"
              @change="handleVlmToggle"
            />
            <div
              class="w-11 h-6 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border after:rounded-full after:h-5 after:w-5 after:transition-all"
              :style="{ background: vlmEnabled ? 'var(--color-brand-primary)' : 'var(--color-bg-tertiary)' }"
            ></div>
          </label>
        </div>
        <div v-if="vlmEnabled" class="mt-4 p-3 rounded-lg" style="background: var(--color-bg-secondary);">
          <p class="text-xs" style="color: var(--color-text-tertiary);">
            VLM 提供商和模型请在左侧「VLM 配置」选项卡中设置。
          </p>
        </div>
      </div>
    </section>

    <!-- ════════════════════════════════════════ -->
    <!-- 资源库更新 -->
    <!-- ════════════════════════════════════════ -->
    <section class="proxy-section">
      <h3 class="section-title">资源库更新</h3>
      <p class="section-desc">
        更新外部依赖资源：角色数据 (gchar)、风格模板 (Anima-Style-Explorer)、中文桥接索引。
        需要网络连接，更新过程约 10–30 秒。
      </p>

      <div class="proxy-card mt-4 p-5 rounded-lg border">
        <div class="flex items-center justify-between">
          <div>
            <div class="text-sm font-bold proxy-label">当前版本</div>
            <div class="text-xs mt-1 space-y-0.5" style="color: var(--color-text-tertiary);">
              <div>gchar: <code>{{ gcharVersion }}</code></div>
              <div>Anima: <code>{{ animaHead }}</code></div>
              <div>桥接条目: <code>{{ bridgeEntries.toLocaleString() }}</code></div>
            </div>
          </div>
          <button
            @click="handleResourceUpdate"
            :disabled="resourceUpdating"
            class="px-4 py-1.5 text-xs font-bold rounded proxy-save-btn"
          >{{ resourceUpdating ? '更新中...' : '更新资源库' }}</button>
        </div>

        <!-- 更新日志 -->
        <div
          v-if="updateResult"
          class="mt-4 p-3 rounded-lg text-xs font-mono whitespace-pre-wrap max-h-48 overflow-y-auto"
          style="background: var(--color-bg-secondary); color: var(--color-text-tertiary);"
        >{{ updateResult }}</div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { get as apiGet, post } from '@/utils/request'
import { useNotify } from '@/composables/useNotify'
import { useVlmStore } from '@/stores/useVlmStore'
import AppearanceConfigPanel from './AppearanceConfigPanel.vue'

const notify = useNotify()
const vlmStore = useVlmStore()

const searchProxyEnabled = ref(false)
const searchProxyUrl = ref('')
const searchSaving = ref(false)
const vlmEnabled = ref(vlmStore.vlmEnabled)

// ── 资源库更新 ──
const gcharVersion = ref('...')
const animaHead = ref('...')
const bridgeEntries = ref(0)
const resourceUpdating = ref(false)
const updateResult = ref('')

async function loadResourceStatus() {
  try {
    const res = await apiGet<any>('/api/settings/resources')
    const data = res?.data || res
    gcharVersion.value = data.gchar_version || 'unknown'
    animaHead.value = data.anima_head || 'unknown'
    bridgeEntries.value = data.bridge_entries || 0
  } catch { /* 接口未就绪时保持默认 */ }
}

async function handleResourceUpdate() {
  resourceUpdating.value = true
  updateResult.value = ''
  try {
    const res = await post<any>('/api/settings/resources/update')
    const data = res?.data || res
    if (data.success) {
      notify.success('资源库更新完成')
      // 刷新状态
      gcharVersion.value = data.gchar_version || gcharVersion.value
      animaHead.value = data.anima_head || animaHead.value
      bridgeEntries.value = data.bridge_entries || bridgeEntries.value
    } else {
      notify.error(data.error || '更新失败')
    }
    if (data.stdout) {
      updateResult.value = data.stdout
    }
    if (data.stderr) {
      updateResult.value = (updateResult.value + '\n' + data.stderr).trim()
    }
  } catch (e: any) {
    notify.error('更新请求失败: ' + (e?.message || '网络错误'))
  } finally {
    resourceUpdating.value = false
  }
}

async function loadSearchProxy() {
  try {
    const res = await apiGet<any>('/api/settings/search')
    const data = res?.data || res
    searchProxyEnabled.value = data.search_proxy_enabled === 'true'
    searchProxyUrl.value = data.search_proxy_url || ''
  } catch { /* 接口未就绪时保持默认 */ }
}

async function handleSearchProxyToggle() {
  searchSaving.value = true
  try {
    await post('/api/settings/search', {
      search_proxy_enabled: String(searchProxyEnabled.value),
      search_proxy_url: searchProxyUrl.value,
    })
    notify.success(searchProxyEnabled.value ? '搜索代理已开启' : '搜索代理已关闭')
  } catch {
    notify.error('保存失败，请重试')
    searchProxyEnabled.value = !searchProxyEnabled.value
  } finally {
    searchSaving.value = false
  }
}

async function handleSearchProxySave() {
  searchSaving.value = true
  try {
    await post('/api/settings/search', {
      search_proxy_enabled: String(searchProxyEnabled.value),
      search_proxy_url: searchProxyUrl.value,
    })
    notify.success('代理配置已保存')
  } catch {
    notify.error('保存失败，请重试')
  } finally {
    searchSaving.value = false
  }
}

function handleVlmToggle() {
  vlmStore.setVlmEnabled(vlmEnabled.value)
  notify.success(vlmEnabled.value ? 'VLM 图片解析已开启' : 'VLM 图片解析已关闭')
}

onMounted(() => {
  loadSearchProxy()
  loadResourceStatus()
})
</script>

<style scoped>
.section-title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.section-desc {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  margin-top: 2px;
}

.proxy-card {
  background: var(--color-bg-tertiary);
  border-color: var(--color-border-primary);
}

.proxy-label {
  color: var(--color-text-primary);
}

.proxy-field-label {
  color: var(--color-text-tertiary);
}

.input-base {
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  color: var(--color-text-primary);
}
.input-base::placeholder {
  color: var(--color-text-quaternary);
}
.input-base:focus {
  border-color: var(--color-primary-500);
  outline: none;
}

.proxy-save-btn {
  background: var(--color-primary-500);
  color: var(--color-text-on-brand, var(--color-text-inverse));
}
.proxy-save-btn:hover:not(:disabled) {
  background: var(--color-primary-600);
}
.proxy-save-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
