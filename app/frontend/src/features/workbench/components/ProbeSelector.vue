<!-- frontend/src/features/workbench/components/ProbeSelector.vue -->

<script setup lang="ts">
import { computed } from 'vue'
import { useProbeRouting } from '../composables/useProbeRouting'

const {
    probes,
    selectedProbeId,
    onlineProbes,
    selectProbe,
    getVramUsagePercent
} = useProbeRouting()

// 获取状态颜色
function getStatusColor(status: string): string {
    const colors: Record<string, string> = {
        'online': '#4CAF50',
        'offline': '#888',
        'busy': '#FF9800'
    }
    return colors[status] || '#888'
}

// 获取状态文本
function getStatusText(status: string): string {
    const texts: Record<string, string> = {
        'online': '在线',
        'offline': '离线',
        'busy': '繁忙'
    }
    return texts[status] || status
}
</script>

<template>
    <div class="probe-selector">
        <div class="selector-header">
            <h3 class="section-title">🖥️ 选择探针</h3>
            <span class="probe-count">{{ onlineProbes.length }}/{{ probes.length }} 在线</span>
        </div>

        <div class="probe-list">
            <!-- 自动路由选项 -->
            <div
                :class="['probe-card', { selected: selectedProbeId === 'auto' }]"
                @click="selectProbe('auto')"
            >
                <div class="probe-icon">🤖</div>
                <div class="probe-content">
                    <div class="probe-name">智能路由</div>
                    <div class="probe-description">自动选择最佳探针</div>
                </div>
                <div class="probe-badge auto">AUTO</div>
            </div>

            <!-- 探针列表 -->
            <div
                v-for="probe in probes"
                :key="probe.id"
                :class="['probe-card', { selected: selectedProbeId === probe.id, offline: probe.status === 'offline' }]"
                @click="probe.status === 'online' && selectProbe(probe.id)"
            >
                <div class="probe-icon">
                    <div class="status-dot" :style="{ backgroundColor: getStatusColor(probe.status) }"></div>
                </div>
                <div class="probe-content">
                    <div class="probe-name">{{ probe.name }}</div>
                    <div class="probe-gpu">{{ probe.gpu_name }}</div>

                    <!-- VRAM 使用条 -->
                    <div class="vram-bar" v-if="probe.status === 'online' && probe.vram_total > 0">
                        <div class="vram-fill" :style="{ width: `${getVramUsagePercent(probe)}%` }"></div>
                    </div>
                    <div class="vram-text" v-if="probe.status === 'online' && probe.vram_total > 0">
                        {{ (probe.vram_used / 1024).toFixed(1) }}GB / {{ (probe.vram_total / 1024).toFixed(1) }}GB
                    </div>
                </div>
                <div class="probe-badge" :style="{ color: getStatusColor(probe.status) }">
                    {{ getStatusText(probe.status) }}
                </div>
            </div>

            <!-- 空状态 -->
            <div v-if="probes.length === 0" class="empty-state">
                <div class="empty-icon">🔌</div>
                <div class="empty-text">暂无可用探针</div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.probe-selector {
    display: flex;
    flex-direction: column;
    gap: 16px;
}

.selector-header {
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

.probe-count {
    font-size: 12px;
    color: #888;
}

.probe-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.probe-card {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    cursor: pointer;
    transition: all 0.2s;
}

.probe-card:hover:not(.offline) {
    background: rgba(255, 255, 255, 0.05);
    border-color: rgba(255, 255, 255, 0.2);
}

.probe-card.selected {
    background: var(--color-brand-primary-soft);
    border-color: var(--primary-color, var(--color-brand-primary));
}

.probe-card.offline {
    opacity: 0.5;
    cursor: not-allowed;
}

.probe-icon {
    position: relative;
    font-size: 24px;
    flex-shrink: 0;
}

.status-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    position: absolute;
    top: 0;
    right: 0;
    border: 2px solid rgba(0, 0, 0, 0.8);
}

.probe-content {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 4px;
}

.probe-name {
    font-size: 14px;
    font-weight: 600;
    color: #fff;
}

.probe-gpu {
    font-size: 12px;
    color: #888;
}

.probe-description {
    font-size: 12px;
    color: #888;
}

.vram-bar {
    width: 100%;
    height: 4px;
    background: rgba(255, 255, 255, 0.1);
    border-radius: 2px;
    overflow: hidden;
    margin-top: 4px;
}

.vram-fill {
    height: 100%;
    background: linear-gradient(90deg, #4CAF50, #FF9800);
    transition: width 0.3s;
}

.vram-text {
    font-size: 11px;
    color: #666;
    margin-top: 2px;
}

.probe-badge {
    padding: 4px 8px;
    background: rgba(255, 255, 255, 0.05);
    border-radius: 4px;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}

.probe-badge.auto {
    background: rgba(102, 126, 234, 0.2);
    color: #667eea;
}

.empty-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12px;
    padding: 40px 20px;
}

.empty-icon {
    font-size: 48px;
    opacity: 0.5;
}

.empty-text {
    font-size: 14px;
    color: #888;
}
</style>
