<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useTemplateManagement } from './composables/useTemplateManagement'
import { useBatchGeneration } from './composables/useBatchGeneration'
import { useTaskQueue } from './composables/useTaskQueue'
import { useProbeRouting } from './composables/useProbeRouting'
import TemplateSelector from './components/TemplateSelector.vue'
import ParamEditor from './components/ParamEditor.vue'
import TaskQueue from './components/TaskQueue.vue'
import ProbeSelector from './components/ProbeSelector.vue'
import ResultGallery from './components/ResultGallery.vue'
import { useNotify } from '@/composables/useNotify'
import PageHeader from '@/components/layout/PageHeader.vue'
import { Factory } from 'lucide-vue-next'

const notify = useNotify()

// 模板管理
const {
    selectedTemplate,
    loadTemplates
} = useTemplateManagement()

// 批量生成
const {
    generateBatch
} = useBatchGeneration()

// 任务队列
const {
    tasks,
    addTasks,
    startPolling,
    stopPolling
} = useTaskQueue()

// 探针路由
const {
    selectedProbeId,
    loadProbes,
    getOptimalProbe
} = useProbeRouting()

// 当前参数
const currentParams = ref<Record<string, any>>({})

// 处理生成
async function handleGenerate(params: Record<string, any>, count: number = 1) {
    if (!selectedTemplate.value) {
        notify.warning('请先选择模板')
        return
    }

    try {
        // 确定目标探针
        let targetProbeId = selectedProbeId.value
        if (targetProbeId === 'auto') {
            const optimalProbe = getOptimalProbe()
            if (!optimalProbe) {
                notify.error('没有可用的探针')
                return
            }
            targetProbeId = optimalProbe.id
        }

        // 生成参数列表
        const paramsList = count === 1
            ? [params]
            : Array(count).fill(null).map((_, i) => ({
                ...params,
                seed: params.seed === -1
                    ? Math.floor(Math.random() * 2147483647)
                    : params.seed + i
            }))

        // 批量提交
        const newTasks = await generateBatch({
            template_id: selectedTemplate.value.id,
            params_list: paramsList,
            probe_id: targetProbeId
        })

        // 添加到队列
        addTasks(newTasks as any)

    } catch (error) {
        console.error('Generation failed:', error)
        notify.error('生成失败，请查看控制台')
    }
}

// 初始化
onMounted(async () => {
    await Promise.all([
        loadTemplates(),
        loadProbes()
    ])
    startPolling()
})

// 清理
onUnmounted(() => {
    stopPolling()
})
</script>

<template>
    <div class="workbench-view">
        <div class="px-4 pt-4">
            <PageHeader :icon="Factory" title="深度工作站" subtitle="Advanced Workbench · 模板 → 参数 → 生成 → 队列" />
        </div>

        <div class="main-content">
            <div class="left-panel">
                <div class="panel-section">
                    <TemplateSelector />
                </div>
                <div class="panel-section" v-if="selectedTemplate">
                    <ParamEditor
                        :template="selectedTemplate"
                        v-model="currentParams"
                        @generate="handleGenerate"
                    />
                </div>
                <div class="panel-section">
                    <ProbeSelector />
                </div>
            </div>

            <div class="center-panel">
                <ResultGallery />
            </div>

            <div class="right-panel">
                <TaskQueue />
            </div>
        </div>
    </div>
</template>

<style scoped>
.workbench-view {
    display: flex;
    flex-direction: column;
    height: 100%;
    background: var(--color-bg-primary);
}

.main-content {
    flex: 1;
    display: flex;
    overflow: hidden;
    padding: 16px;
    gap: 16px;
}

.left-panel {
    width: 360px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    gap: 16px;
    overflow-y: auto;
    padding-right: 4px;
}

.center-panel {
    flex: 1;
    display: flex;
    flex-direction: column;
    min-width: 0;
    background: rgba(0, 0, 0, 0.4);
    border: 1px solid var(--color-border-primary);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: inset 0 0 20px rgba(0, 0, 0, 0.5);
}

.right-panel {
    width: 340px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    background: rgba(255, 255, 255, 0.02);
    border: 1px solid var(--color-border-primary);
    border-radius: 12px;
    padding: 16px;
    overflow: hidden;
}

.panel-section {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid var(--color-border-primary);
    border-radius: 12px;
    padding: 16px;
}

.left-panel::-webkit-scrollbar { width: 4px; }
.left-panel::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.1); border-radius: 4px; }

@media (max-width: 1024px) {
    .main-content { flex-direction: column; overflow-y: auto; }
    .left-panel, .right-panel { width: 100%; }
    .center-panel { height: 600px; flex: none; }
}
</style>