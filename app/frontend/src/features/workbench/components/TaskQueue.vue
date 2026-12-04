<script setup lang="ts">
import { useTaskQueue } from '../composables/useTaskQueue'

const {
    tasks, stats,
    activeTaskId, setActiveTask, // 🚨 引入控制焦点的方法
    cancelTask, retryTask, deleteTask, clearCompleted
} = useTaskQueue()

function getStatusColor(status: string): string {
    const colors: Record<string, string> = { 'pending': '#888', 'running': '#2196F3', 'completed': '#4CAF50', 'failed': '#F44336', 'cancelled': '#FF9800' }
    return colors[status] || '#888'
}
function getStatusText(status: string): string {
    const texts: Record<string, string> = { 'pending': '等待中', 'running': '生成中', 'completed': '已完成', 'failed': '失败', 'cancelled': '已取消' }
    return texts[status] || status
}
function formatDuration(ms: number): string {
    const s = Math.floor(ms / 1000); if (s < 60) return `${s}s`; return `${Math.floor(s/60)}m ${s%60}s`
}
function getDuration(task: any): string {
    if (task.completed_at && task.started_at) return formatDuration(task.completed_at - task.started_at)
    if (task.started_at) return formatDuration(Date.now() - task.started_at)
    return '-'
}
</script>

<template>
    <div class="task-queue">
        <div class="queue-header">
            <h3 class="section-title">📋 任务流</h3>
            <button v-if="stats.completed > 0" class="clear-btn" @click="clearCompleted">清空已完成</button>
        </div>

        <div class="task-list">
            <div v-for="task in tasks" :key="task.id" 
                 class="task-card"
                 :class="{ 'is-active': activeTaskId === task.id }"
                 @click="setActiveTask(task.id)">
                
                <div class="task-status-bar" :style="{ backgroundColor: getStatusColor(task.status) }"></div>

                <div class="task-content">
                    <div class="task-header">
                        <div class="task-title">{{ task.template_name }}</div>
                        <div class="task-badge" :style="{ color: getStatusColor(task.status) }">
                            {{ getStatusText(task.status) }}
                        </div>
                    </div>

                    <div class="task-meta">
                        <span class="meta-item"><span class="meta-icon">🎯</span><span class="meta-text">{{ (task.probe_id || '').slice(-6) }}</span></span>
                        <span class="meta-item"><span class="meta-icon">⏱️</span><span class="meta-text">{{ getDuration(task) }}</span></span>
                    </div>

                    <div v-if="task.status === 'running'" class="progress-bar">
                        <div class="progress-fill" :style="{ width: `${task.progress}%` }"></div>
                    </div>
                    <div v-if="task.status === 'failed' && task.error_message" class="error-message">
                        ❌ {{ task.error_message }}
                    </div>

                    <div class="task-actions">
                        <button v-if="task.status === 'running' || task.status === 'pending'" class="action-btn cancel" @click.stop="cancelTask(task.id)">取消</button>
                        <button v-if="task.status === 'failed' || task.status === 'cancelled'" class="action-btn retry" @click.stop="retryTask(task.id)">重试</button>
                        <button v-if="task.status !== 'running'" class="action-btn delete" @click.stop="deleteTask(task.id)">删除</button>
                    </div>
                </div>
            </div>

            <div v-if="tasks.length === 0" class="empty-state">
                <div class="empty-icon">📭</div>
                <div class="empty-text">排队闲置中</div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.task-queue { display: flex; flex-direction: column; height: 100%; }
.queue-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.section-title { font-size: 16px; font-weight: 600; color: #fff; margin: 0; }
.clear-btn { padding: 4px 8px; background: transparent; border: 1px solid rgba(255, 255, 255, 0.2); border-radius: 4px; color: #888; font-size: 12px; cursor: pointer; }
.clear-btn:hover { background: rgba(255, 255, 255, 0.1); color: #fff; }
.task-list { flex: 1; display: flex; flex-direction: column; gap: 10px; overflow-y: auto; padding-right: 4px; }

/* 任务卡片默认态与激活态 */
.task-card {
    position: relative; display: flex; background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.05); border-radius: 8px; overflow: hidden;
    transition: all 0.2s; cursor: pointer;
}
.task-card:hover { background: rgba(255, 255, 255, 0.08); }
.task-card.is-active {
    background: rgba(102, 126, 234, 0.1);
    border-color: #667eea;
    box-shadow: 0 0 15px rgba(102, 126, 234, 0.2);
}

.task-status-bar { width: 4px; flex-shrink: 0; }
.task-content { flex: 1; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.task-header { display: flex; align-items: center; justify-content: space-between; }
.task-title { font-size: 13px; font-weight: 600; color: #fff; }
.task-badge { padding: 3px 6px; background: rgba(0, 0, 0, 0.3); border-radius: 4px; font-size: 10px; font-weight: 600; }
.task-meta { display: flex; gap: 12px; }
.meta-item { display: flex; align-items: center; gap: 4px; font-size: 11px; color: #888; }
.progress-bar { width: 100%; height: 4px; background: rgba(0, 0, 0, 0.5); border-radius: 2px; overflow: hidden; }
.progress-fill { height: 100%; background: linear-gradient(90deg, #2196F3, #00BCD4); transition: width 0.3s; }
.error-message { font-size: 11px; color: #F44336; padding: 6px; background: rgba(244, 67, 54, 0.1); border-radius: 4px; }
.task-actions { display: flex; gap: 8px; margin-top: 4px; }
.action-btn { padding: 4px 12px; background: transparent; border: 1px solid rgba(255, 255, 255, 0.2); border-radius: 4px; font-size: 11px; cursor: pointer; transition: all 0.2s; }
.action-btn.cancel:hover { background: rgba(255, 152, 0, 0.1); color: #FF9800; border-color: #FF9800; }
.action-btn.retry:hover { background: rgba(33, 150, 243, 0.1); color: #2196F3; border-color: #2196F3; }
.action-btn.delete:hover { background: rgba(244, 67, 54, 0.1); color: #F44336; border-color: #F44336; }

.task-list::-webkit-scrollbar { width: 4px; }
.task-list::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 4px; }

.empty-state { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; height: 100%; opacity: 0.6; }
.empty-icon { font-size: 40px; }
.empty-text { font-size: 13px; color: #888; }
</style>