<script setup lang="ts">
import { computed } from 'vue'
import { useTaskQueue } from '../composables/useTaskQueue'

const { tasks, activeTaskId, setActiveTask } = useTaskQueue()

// 当前正在查看的主任务
const activeTask = computed(() => {
    return tasks.value.find(t => t.id === activeTaskId.value) || tasks.value[0]
})

// 底部只显示已经生成完毕出图的记录
const completedTasks = computed(() => {
    return tasks.value.filter(t => t.status === 'completed' && t.result?.image_url)
})

function downloadImage() {
    if (activeTask.value?.result?.image_url) {
        const link = document.createElement('a')
        link.href = activeTask.value.result.image_url
        link.download = `${activeTask.value.template_name}-${activeTask.value.id}.png`
        link.click()
    }
}
</script>

<template>
    <div class="gallery-container">
        <div class="gallery-header" v-if="activeTask">
            <div class="active-title">
                {{ activeTask.template_name }} 
                <span class="task-id-hash">#{{ activeTask.id.slice(-6) }}</span>
            </div>
            <button 
                v-if="activeTask.status === 'completed'" 
                class="download-btn" 
                @click="downloadImage"
            >
                ⬇️ 导出高清原图
            </button>
        </div>

        <div class="main-preview-area">
            <template v-if="activeTask">
                <img 
                    v-if="activeTask.result?.image_url" 
                    :src="activeTask.result.image_url" 
                    class="main-image" 
                />
                
                <div v-else-if="activeTask.status === 'running' || activeTask.status === 'pending'" class="status-overlay running">
                    <div class="spinner"></div>
                    <div class="status-text">引擎调度渲染中...</div>
                    <div class="status-progress">{{ activeTask.progress || 0 }}%</div>
                </div>

                <div v-else class="status-overlay failed">
                    <span class="error-icon">⚠️</span>
                    <div class="status-text">任务中止或发生异常</div>
                </div>
            </template>

            <div v-else class="status-overlay empty">
                <span class="empty-icon">🌌</span>
                <div class="status-text">设置参数并点击生成</div>
            </div>
        </div>

        <div class="thumbnail-strip" v-if="completedTasks.length > 0">
            <div 
                v-for="task in completedTasks" 
                :key="task.id"
                class="thumb-item" 
                :class="{ 'is-active': activeTaskId === task.id }"
                @click="setActiveTask(task.id)"
            >
                <img :src="task.result!.image_url" />
            </div>
        </div>
    </div>
</template>

<style scoped>
.gallery-container {
    display: flex;
    flex-direction: column;
    height: 100%;
}

/* 顶部操作区 */
.gallery-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 20px;
    background: rgba(0, 0, 0, 0.5);
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}
.active-title {
    font-size: 14px;
    font-weight: 600;
    color: #fff;
}
.task-id-hash {
    font-family: monospace;
    color: #667eea;
    margin-left: 6px;
    font-size: 12px;
}
.download-btn {
    padding: 6px 14px;
    background: #667eea;
    color: #fff;
    border: none;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.2s;
}
.download-btn:hover { background: #764ba2; }

/* 中心视窗 */
.main-preview-area {
    flex: 1;
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
    background: repeating-conic-gradient(rgba(255,255,255,0.02) 0 15deg, transparent 15deg 30deg);
}
.main-image {
    width: 100%;
    height: 100%;
    object-fit: contain; /* 保证原图比例完整显示在视窗内 */
    box-shadow: 0 0 40px rgba(0,0,0,0.8);
}

/* 视窗状态指示 */
.status-overlay {
    display: flex; flex-direction: column; align-items: center; gap: 16px; opacity: 0.7;
}
.spinner {
    width: 40px; height: 40px; border: 3px solid rgba(102,126,234,0.3); border-top-color: #667eea;
    border-radius: 50%; animation: spin 1s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
.status-text { font-size: 14px; color: #fff; letter-spacing: 2px; }
.status-progress { font-size: 24px; font-weight: bold; font-family: monospace; color: #667eea; }
.error-icon { font-size: 40px; }
.empty-icon { font-size: 60px; opacity: 0.3; }

/* 底部胶片条 */
.thumbnail-strip {
    display: flex;
    gap: 8px;
    padding: 12px;
    background: #050505;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
    overflow-x: auto;
}
.thumbnail-strip::-webkit-scrollbar { height: 6px; }
.thumbnail-strip::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 4px; }

.thumb-item {
    flex-shrink: 0;
    width: 60px;
    height: 60px;
    border-radius: 6px;
    overflow: hidden;
    cursor: pointer;
    border: 2px solid transparent;
    opacity: 0.5;
    transition: all 0.2s;
}
.thumb-item img {
    width: 100%; height: 100%; object-fit: cover;
}
.thumb-item:hover { opacity: 0.8; }
.thumb-item.is-active {
    opacity: 1;
    border-color: #667eea;
    box-shadow: 0 0 10px rgba(102,126,234,0.5);
    transform: translateY(-2px);
}
</style>