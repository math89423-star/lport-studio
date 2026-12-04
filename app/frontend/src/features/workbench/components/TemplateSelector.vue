<!-- frontend/src/features/workbench/components/TemplateSelector.vue -->

<script setup lang="ts">
import { computed } from 'vue'
import { useTemplateManagement } from '../composables/useTemplateManagement'

const {
    filteredTemplates,
    categories,
    selectedTemplate,
    loading,
    searchQuery,
    categoryFilter,
    selectTemplate
} = useTemplateManagement()

// 获取分类显示名称
function getCategoryLabel(category: string): string {
    const labels: Record<string, string> = {
        'all': '全部',
        'general': '通用',
        '基础': '基础',
        '进阶': '进阶'
    }
    return labels[category] || category
}
</script>

<template>
    <div class="template-selector">
        <div class="selector-header">
            <h3 class="section-title">📦 选择模板</h3>
        </div>

        <!-- 搜索和筛选 -->
        <div class="filters">
            <input
                v-model="searchQuery"
                type="text"
                placeholder="搜索模板..."
                class="search-input"
            />

            <div class="category-tabs">
                <button
                    v-for="cat in categories"
                    :key="cat"
                    :class="['category-tab', { active: categoryFilter === cat }]"
                    @click="categoryFilter = cat"
                >
                    {{ getCategoryLabel(cat) }}
                </button>
            </div>
        </div>

        <!-- 加载状态 -->
        <div v-if="loading" class="loading-state">
            <div class="loading-spinner"></div>
            <div class="loading-text">加载模板中...</div>
        </div>

        <!-- 模板列表 -->
        <div v-else class="template-list">
            <div
                v-for="template in filteredTemplates"
                :key="template.id"
                :class="['template-card', { selected: selectedTemplate?.id === template.id }]"
                @click="selectTemplate(template)"
            >
                <div class="card-icon">{{ template.icon }}</div>
                <div class="card-content">
                    <div class="card-title">{{ template.name }}</div>
                    <div class="card-description">{{ template.description }}</div>
                    <div class="card-meta">
                        <span class="meta-item">
                            <span class="meta-icon">⏱️</span>
                            <span class="meta-text">~{{ template.estimated_time_sec }}s</span>
                        </span>
                        <span class="meta-item" v-if="template.success_rate > 0">
                            <span class="meta-icon">✅</span>
                            <span class="meta-text">{{ Math.round(template.success_rate * 100) }}%</span>
                        </span>
                    </div>
                </div>
            </div>

            <!-- 空状态 -->
            <div v-if="filteredTemplates.length === 0" class="empty-state">
                <div class="empty-icon">🔍</div>
                <div class="empty-text">未找到匹配的模板</div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.template-selector {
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

.filters {
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.search-input {
    width: 100%;
    padding: 10px 12px;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    color: #fff;
    font-size: 14px;
    transition: all 0.2s;
}

.search-input:focus {
    outline: none;
    border-color: var(--primary-color, var(--color-brand-primary));
    box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}

.category-tabs {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
}

.category-tab {
    padding: 6px 12px;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 6px;
    color: #888;
    font-size: 13px;
    cursor: pointer;
    transition: all 0.2s;
}

.category-tab:hover {
    background: rgba(255, 255, 255, 0.08);
    color: #ccc;
}

.category-tab.active {
    background: var(--color-brand-primary-soft);
    border-color: var(--primary-color, var(--color-brand-primary));
    color: var(--primary-color, var(--color-brand-primary));
}

.loading-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12px;
    padding: 40px 20px;
}

.loading-spinner {
    width: 40px;
    height: 40px;
    border: 3px solid rgba(255, 255, 255, 0.1);
    border-top-color: var(--primary-color, var(--color-brand-primary));
    border-radius: 50%;
    animation: spin 1s linear infinite;
}

@keyframes spin {
    to {
        transform: rotate(360deg);
    }
}

.loading-text {
    font-size: 14px;
    color: #888;
}

.template-list {
    display: flex;
    flex-direction: column;
    gap: 12px;
    max-height: 400px;
    overflow-y: auto;
}

.template-card {
    display: flex;
    gap: 12px;
    padding: 12px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    cursor: pointer;
    transition: all 0.2s;
}

.template-card:hover {
    background: rgba(255, 255, 255, 0.05);
    border-color: rgba(255, 255, 255, 0.2);
}

.template-card.selected {
    background: var(--color-brand-primary-soft);
    border-color: var(--primary-color, var(--color-brand-primary));
}

.card-icon {
    font-size: 32px;
    flex-shrink: 0;
}

.card-content {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 6px;
}

.card-title {
    font-size: 14px;
    font-weight: 600;
    color: #fff;
}

.card-description {
    font-size: 12px;
    color: #888;
    line-height: 1.4;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
}

.card-meta {
    display: flex;
    gap: 12px;
    margin-top: 4px;
}

.meta-item {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 12px;
    color: #666;
}

.meta-icon {
    font-size: 14px;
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
