<!-- frontend/src/features/workbench/components/ParamEditor.vue -->

<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import type { Template, ParamDefinition } from '../types'
import MultiSourceParamControl from '@/shared/param-sources/MultiSourceParamControl.vue'
import { getParamSources } from '@/shared/param-sources/registry'
import '@/shared/param-sources/mask'

interface Props {
    template: Template
    modelValue: Record<string, any>
}

interface Emits {
    (e: 'update:modelValue', value: Record<string, any>): void
    (e: 'generate', params: Record<string, any>, count: number): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const batchCount = ref(1)
const params = ref<Record<string, any>>({})
const collapsedGroups = ref<Set<string>>(new Set())

watch(() => props.template, (tpl) => {
    if (!tpl?.exposed_params?.length) return
    const initial: Record<string, any> = {}
    for (const p of tpl.exposed_params) {
        if (!p.hidden) initial[p.key] = p.default ?? null
    }
    params.value = initial
    emit('update:modelValue', initial)
    collapsedGroups.value = new Set()
}, { immediate: true })

function updateParam(key: string, value: any) {
    params.value[key] = value
    emit('update:modelValue', { ...params.value })
}

function toggleGroup(groupKey: string) {
    if (collapsedGroups.value.has(groupKey)) {
        collapsedGroups.value.delete(groupKey)
    } else {
        collapsedGroups.value.add(groupKey)
    }
}

interface NodeGroup {
    key: string       // node_id or '__ungrouped__'
    label: string     // group name or node_id
    params: ParamDefinition[]
    topoIndex: number
}

const nodeGroups = computed((): NodeGroup[] => {
    const tpl = props.template
    if (!tpl?.exposed_params?.length) return []

    const topoOrder: string[] = tpl.topological_order ?? []
    const topoMap = new Map(topoOrder.map((id, i) => [id, i]))

    const buckets = new Map<string, NodeGroup>()

    const visible = tpl.exposed_params
        .filter(p => !p.hidden)
        .slice()
        .sort((a, b) => (a.display_order ?? 999) - (b.display_order ?? 999))

    for (const p of visible) {
        const inj = p.inject?.[0]
        const nodeId = inj?.node_id ?? '__ungrouped__'
        const label = p.group || inj?.class_type || nodeId
        const groupKey = `${nodeId}::${label}`

        if (!buckets.has(groupKey)) {
            buckets.set(groupKey, {
                key: groupKey,
                label,
                params: [],
                topoIndex: topoMap.get(nodeId) ?? 9999,
            })
        }
        buckets.get(groupKey)!.params.push(p)
    }

    return [...buckets.values()].sort((a, b) => a.topoIndex - b.topoIndex)
})

function isMultiSource(param: ParamDefinition): boolean {
  const portType = param.semantic_role || param.type || ''
  return getParamSources(portType).length > 0
}

function handleGenerate() {
    emit('generate', params.value, batchCount.value)
}

function optionValue(opt: any): any {
    return typeof opt === 'object' ? opt.value : opt
}
function optionLabel(opt: any): string {
    return typeof opt === 'object' ? opt.label : String(opt)
}
</script>

<template>
    <div class="param-editor">
        <div class="editor-header">
            <h3 class="section-title">⚙️ 参数编辑</h3>
        </div>

        <div class="param-list">
            <!-- 空状态 -->
            <div v-if="nodeGroups.length === 0" class="empty-state">
                <div class="empty-icon">📝</div>
                <div class="empty-text">该模板无可编辑参数</div>
            </div>

            <!-- 按节点分组 -->
            <div v-for="group in nodeGroups" :key="group.key" class="node-group">
                <button
                    class="group-header"
                    :class="{ collapsed: collapsedGroups.has(group.key) }"
                    @click="toggleGroup(group.key)"
                >
                    <span class="group-chevron">{{ collapsedGroups.has(group.key) ? '▶' : '▼' }}</span>
                    <span class="group-label">{{ group.label }}</span>
                    <span class="group-count">{{ group.params.length }}</span>
                </button>

                <div v-show="!collapsedGroups.has(group.key)" class="group-body">
                    <div v-for="param in group.params" :key="param.key" class="param-field">
                        <label class="param-label">{{ param.label }}</label>
                        <div v-if="param.description" class="param-description">{{ param.description }}</div>

                        <!-- Multi-source param control -->
                        <MultiSourceParamControl
                            v-if="isMultiSource(param)"
                            :model-value="typeof params[param.key] === 'string' ? params[param.key] : null"
                            :port-type="param.semantic_role || param.type || ''"
                            :sibling-values="params"
                            host-type="workbench"
                            @update:model-value="updateParam(param.key, $event)"
                        />

                        <!-- textarea -->
                        <textarea
                            v-if="!isMultiSource(param) && param.type === 'textarea'"
                            :value="params[param.key]"
                            :placeholder="param.label"
                            class="param-textarea"
                            rows="3"
                            @input="updateParam(param.key, ($event.target as HTMLTextAreaElement).value)"
                        />

                        <!-- text / string -->
                        <input
                            v-else-if="!isMultiSource(param) && (param.type === 'string' || param.type === 'text')"
                            :value="params[param.key]"
                            type="text"
                            :placeholder="param.label"
                            class="param-input"
                            @input="updateParam(param.key, ($event.target as HTMLInputElement).value)"
                        />

                        <!-- number / integer -->
                        <input
                            v-else-if="!isMultiSource(param) && (param.type === 'number' || param.type === 'integer' || param.type === 'int')"
                            :value="params[param.key]"
                            type="number"
                            :min="param.min"
                            :max="param.max"
                            :step="param.step ?? 1"
                            class="param-input"
                            @input="updateParam(param.key, Number(($event.target as HTMLInputElement).value))"
                        />

                        <!-- slider / float -->
                        <div v-else-if="!isMultiSource(param) && (param.type === 'slider' || param.type === 'float')" class="slider-wrapper">
                            <input
                                :value="params[param.key]"
                                type="range"
                                :min="param.min ?? 0"
                                :max="param.max ?? 100"
                                :step="param.step ?? 0.1"
                                class="param-slider"
                                @input="updateParam(param.key, Number(($event.target as HTMLInputElement).value))"
                            />
                            <span class="slider-value">{{ params[param.key] }}</span>
                        </div>

                        <!-- combo / select -->
                        <select
                            v-else-if="!isMultiSource(param) && (param.type === 'combo' || param.type === 'select')"
                            :value="params[param.key]"
                            class="param-select"
                            @change="updateParam(param.key, ($event.target as HTMLSelectElement).value)"
                        >
                            <option
                                v-for="opt in param.options"
                                :key="optionValue(opt)"
                                :value="optionValue(opt)"
                            >{{ optionLabel(opt) }}</option>
                        </select>

                        <!-- seed -->
                        <div v-else-if="!isMultiSource(param) && param.type === 'seed'" class="seed-wrapper">
                            <input
                                :value="params[param.key]"
                                type="number"
                                class="param-input"
                                @input="updateParam(param.key, Number(($event.target as HTMLInputElement).value))"
                            />
                            <button class="random-btn" @click="updateParam(param.key, Math.floor(Math.random() * 2147483647))">🎲</button>
                        </div>

                        <!-- boolean / checkbox -->
                        <label v-else-if="!isMultiSource(param) && (param.type === 'boolean' || param.type === 'checkbox')" class="checkbox-wrapper">
                            <input
                                type="checkbox"
                                :checked="params[param.key]"
                                @change="updateParam(param.key, ($event.target as HTMLInputElement).checked)"
                            />
                            <span class="checkbox-label">{{ params[param.key] ? '是' : '否' }}</span>
                        </label>

                        <!-- fallback text -->
                        <input
                            v-else-if="!isMultiSource(param)"
                            :value="params[param.key]"
                            type="text"
                            :placeholder="param.label"
                            class="param-input"
                            @input="updateParam(param.key, ($event.target as HTMLInputElement).value)"
                        />
                    </div>
                </div>
            </div>
        </div>

        <!-- 批量设置 -->
        <div class="batch-section">
            <label class="param-label">批量生成数量</label>
            <div class="batch-input-wrapper">
                <input v-model.number="batchCount" type="number" min="1" max="100" class="param-input" />
                <span class="batch-hint">张</span>
            </div>
        </div>

        <!-- 生成按钮 -->
        <div class="action-bar">
            <button class="generate-btn" @click="handleGenerate">
                <span class="btn-icon">🚀</span>
                <span class="btn-text">生成 {{ batchCount }} 张</span>
            </button>
        </div>
    </div>
</template>

<style scoped>
.param-editor {
    display: flex;
    flex-direction: column;
    gap: 16px;
}

.editor-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.section-title {
    font-size: 16px;
    font-weight: 600;
    color: #fff;
    margin: 0;
}

.param-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
    max-height: 480px;
    overflow-y: auto;
}

/* ---- node group ---- */
.node-group {
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 8px;
    overflow: hidden;
}

.group-header {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 12px;
    background: rgba(255, 255, 255, 0.05);
    border: none;
    cursor: pointer;
    color: #ccc;
    font-size: 12px;
    font-weight: 600;
    text-align: left;
    transition: background 0.15s;
    letter-spacing: 0.03em;
    text-transform: uppercase;
}

.group-header:hover {
    background: rgba(255, 255, 255, 0.09);
}

.group-chevron {
    font-size: 9px;
    color: #888;
    flex-shrink: 0;
}

.group-label {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.group-count {
    font-size: 11px;
    color: #666;
    background: rgba(255, 255, 255, 0.06);
    padding: 1px 6px;
    border-radius: 10px;
    flex-shrink: 0;
}

.group-body {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 12px;
}

/* ---- param field ---- */
.param-field {
    display: flex;
    flex-direction: column;
    gap: 5px;
}

.param-label {
    font-size: 13px;
    font-weight: 500;
    color: #ccc;
}

.param-description {
    font-size: 11px;
    color: #888;
    line-height: 1.4;
}

.param-input,
.param-select,
.param-textarea {
    width: 100%;
    padding: 8px 10px;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 6px;
    color: #fff;
    font-size: 13px;
    transition: all 0.2s;
    box-sizing: border-box;
}

.param-textarea {
    resize: vertical;
    font-family: inherit;
    line-height: 1.5;
}

.param-input:focus,
.param-select:focus,
.param-textarea:focus {
    outline: none;
    border-color: var(--primary-color, var(--color-brand-primary));
    box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}

.slider-wrapper {
    display: flex;
    align-items: center;
    gap: 10px;
}

.param-slider {
    flex: 1;
    height: 4px;
    background: rgba(255, 255, 255, 0.1);
    border-radius: 2px;
    outline: none;
    -webkit-appearance: none;
}

.param-slider::-webkit-slider-thumb {
    -webkit-appearance: none;
    width: 14px;
    height: 14px;
    background: var(--primary-color, var(--color-brand-primary));
    border-radius: 50%;
    cursor: pointer;
}

.param-slider::-moz-range-thumb {
    width: 14px;
    height: 14px;
    background: var(--primary-color, var(--color-brand-primary));
    border-radius: 50%;
    cursor: pointer;
    border: none;
}

.slider-value {
    min-width: 50px;
    text-align: right;
    font-size: 13px;
    font-weight: 500;
    color: var(--primary-color, var(--color-brand-primary));
}

.seed-wrapper {
    display: flex;
    gap: 8px;
}

.random-btn {
    width: 40px;
    height: 36px;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 6px;
    font-size: 18px;
    cursor: pointer;
    transition: all 0.2s;
    flex-shrink: 0;
}

.random-btn:hover {
    background: rgba(255, 255, 255, 0.1);
    transform: rotate(90deg);
}

.checkbox-wrapper {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
}

.checkbox-label {
    font-size: 13px;
    color: #ccc;
}

/* ---- batch + action ---- */
.batch-section {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding-top: 12px;
    border-top: 1px solid rgba(255, 255, 255, 0.1);
}

.batch-input-wrapper {
    display: flex;
    align-items: center;
    gap: 8px;
}

.batch-hint {
    font-size: 13px;
    color: #888;
}

.action-bar {
    padding-top: 12px;
    border-top: 1px solid rgba(255, 255, 255, 0.1);
}

.generate-btn {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    padding: 14px 20px;
    background: linear-gradient(135deg, #4CAF50 0%, #45a049 100%);
    border: none;
    border-radius: 10px;
    color: white;
    font-size: 15px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.2s;
    box-shadow: 0 4px 12px rgba(76, 175, 80, 0.3);
}

.generate-btn:hover {
    transform: translateY(-2px);
    box-shadow: 0 6px 20px rgba(76, 175, 80, 0.4);
}

.generate-btn:active {
    transform: translateY(0);
}

.btn-icon { font-size: 18px; }
.btn-text { flex: 1; }

.empty-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12px;
    padding: 40px 20px;
}

.empty-icon { font-size: 48px; opacity: 0.5; }
.empty-text { font-size: 14px; color: #888; }

.param-list::-webkit-scrollbar { width: 4px; }
.param-list::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 4px; }
</style>
