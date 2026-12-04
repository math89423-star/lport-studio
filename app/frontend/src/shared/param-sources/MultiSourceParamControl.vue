<script setup lang="ts">
import { ref, computed, watch, shallowRef } from 'vue'
import { getParamSources } from './registry'
import type { ProviderContext, ProviderDefinition } from './types'

const props = withDefaults(defineProps<{
  modelValue: string | null
  portType: string
  siblingValues: Record<string, any>
  hostType: 'pipeline' | 'workbench'
  disabled?: boolean
  selectedSource?: string | null
  hasUpstreamConnection?: boolean
  highlightedParam?: string | null
}>(), {
  disabled: false,
  selectedSource: null,
  hasUpstreamConnection: false,
  highlightedParam: null
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | null): void
  (e: 'update:selectedSource', sourceId: string): void
}>()

const providers = computed<ProviderDefinition[]>(() =>
  getParamSources(props.portType)
)

const availableProviders = computed(() =>
  providers.value.filter(p => p.isAvailable(context.value).ok)
)

const context = computed<ProviderContext>(() => {
  const siblingValues = props.siblingValues ?? {}

  // Resolve sourceImage from siblings: check scalar strings, arrays, objects with data/url/path
  function extractImageUrl(val: any): string | null {
    if (typeof val === 'string') {
      if (val && (val.startsWith('data:image/') || val.startsWith('http') || val.startsWith('/') || /\.(png|jpg|jpeg|webp|gif|bmp)$/i.test(val))) {
        return val
      }
      return null
    }
    if (Array.isArray(val)) {
      for (const item of val) {
        const url = extractImageUrl(item)
        if (url) return url
      }
      return null
    }
    if (val && typeof val === 'object') {
      return typeof val.data === 'string' && val.data ? val.data
        : typeof val.url === 'string' && val.url ? val.url
        : typeof val.path === 'string' && val.path ? val.path
        : null
    }
    return null
  }

  let sourceImage: string | null = null
  for (const [, val] of Object.entries(siblingValues)) {
    if (val == null) continue
    const imgVal = extractImageUrl(val)
    if (imgVal) {
      sourceImage = imgVal
      break
    }
  }

  return {
    paramName: '',
    portType: props.portType,
    hostType: props.hostType,
    siblingValues,
    sourceImage,
  }
})

// Determine active provider
function findInitialProvider(): string | null {
  // 1. Restore persisted selection if still available
  if (props.selectedSource) {
    const found = availableProviders.value.find(p => p.id === props.selectedSource)
    if (found) return props.selectedSource
  }
  // 2. Default to first available
  if (availableProviders.value.length > 0) {
    return availableProviders.value[0].id
  }
  return null
}

const activeProviderId = ref<string | null>(findInitialProvider())

watch(() => props.selectedSource, (newVal) => {
  if (newVal && availableProviders.value.some(p => p.id === newVal)) {
    activeProviderId.value = newVal
  }
})

watch(availableProviders, () => {
  if (activeProviderId.value && !availableProviders.value.some(p => p.id === activeProviderId.value)) {
    activeProviderId.value = availableProviders.value[0]?.id ?? null
  }
  if (!activeProviderId.value && availableProviders.value.length > 0) {
    activeProviderId.value = availableProviders.value[0].id
  }
})

const activeProvider = computed(() =>
  providers.value.find(p => p.id === activeProviderId.value) ?? null
)

function selectProvider(providerId: string) {
  activeProviderId.value = providerId
  emit('update:selectedSource', providerId)
}

function onProviderInput(value: string | null) {
  emit('update:modelValue', value)
}

const ActiveComponent = computed(() => activeProvider.value?.component ?? null)

const isDisabled = computed(() => props.disabled || props.hasUpstreamConnection)
</script>

<template>
  <div class="multi-source-control" :class="{ disabled: isDisabled, highlighted: !!highlightedParam }">
    <!-- Upstream connection overlay -->
    <div v-if="hasUpstreamConnection" class="upstream-notice">
      <span class="upstream-icon">🔗</span>
      <span>由上游节点提供</span>
    </div>

    <!-- Source tabs -->
    <div v-if="!hasUpstreamConnection && availableProviders.length > 1" class="source-tabs">
      <button
        v-for="p in providers"
        :key="p.id"
        class="source-tab"
        :class="{ active: p.id === activeProviderId, unavailable: !p.isAvailable(context).ok }"
        :title="!p.isAvailable(context).ok ? p.isAvailable(context).reason : p.label"
        :disabled="isDisabled"
        @click="selectProvider(p.id)"
      >
        {{ p.label }}
      </button>
    </div>

    <!-- Provider content -->
    <div v-if="!hasUpstreamConnection && activeProvider" class="provider-body">
      <component
        :is="ActiveComponent"
        :model-value="modelValue"
        :context="context"
        :disabled="isDisabled"
        @update:model-value="onProviderInput"
      />
    </div>

    <!-- Fallback when no provider available -->
    <div v-if="!hasUpstreamConnection && !activeProvider && availableProviders.length === 0" class="fallback">
      <span class="fallback-text">无可用输入方式</span>
    </div>
  </div>
</template>

<style scoped>
.multi-source-control {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.multi-source-control.disabled {
  opacity: 0.6;
  pointer-events: none;
}

.source-tabs {
  display: flex;
  gap: 2px;
  background: var(--color-surface-card);
  border-radius: 6px;
  padding: 2px;
  overflow: hidden;
}

.source-tab {
  flex: 1;
  padding: 6px 10px;
  border: none;
  background: transparent;
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  border-radius: 4px;
  transition: all 0.15s;
  white-space: nowrap;
}

.source-tab:hover:not(:disabled) {
  color: var(--color-text-primary);
  background: var(--color-interact-hover);
}

.source-tab.active {
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
  font-weight: 600;
}

.source-tab.unavailable {
  opacity: 0.4;
  cursor: not-allowed;
}

.source-tab:disabled {
  cursor: not-allowed;
}

.provider-body {
  padding-top: 2px;
}

.upstream-notice {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 6px;
  font-size: 11px;
  color: var(--color-brand-primary);
}

.upstream-icon {
  font-size: 14px;
}

.fallback {
  padding: 12px;
  text-align: center;
}

.fallback-text {
  font-size: 11px;
  color: var(--color-text-muted);
}
</style>
