<script setup lang="ts">
interface Props {
    type: 'image' | 'card-list' | 'form' | 'table' | 'text'
    count?: number
    height?: string
    width?: string
}

const props = withDefaults(defineProps<Props>(), {
    count: 3,
    height: 'auto',
    width: '100%'
})
</script>

<template>
    <div class="skeleton-wrapper" :style="{ width: props.width }">
        <!-- 图像加载骨架 -->
        <div v-if="type === 'image'" class="skeleton-image" :style="{ height: props.height || '400px' }">
            <div class="shimmer"></div>
            <div class="skeleton-icon">🖼️</div>
        </div>

        <!-- 卡片列表骨架 -->
        <div v-else-if="type === 'card-list'" class="skeleton-cards">
            <div v-for="i in count" :key="i" class="skeleton-card">
                <div class="skeleton-card-image">
                    <div class="shimmer"></div>
                </div>
                <div class="skeleton-card-content">
                    <div class="skeleton-line" style="width: 70%"></div>
                    <div class="skeleton-line" style="width: 90%"></div>
                    <div class="skeleton-line" style="width: 50%"></div>
                </div>
            </div>
        </div>

        <!-- 表单骨架 -->
        <div v-else-if="type === 'form'" class="skeleton-form">
            <div v-for="i in (count || 5)" :key="i" class="skeleton-field">
                <div class="skeleton-label"></div>
                <div class="skeleton-input">
                    <div class="shimmer"></div>
                </div>
            </div>
        </div>

        <!-- 表格骨架 -->
        <div v-else-if="type === 'table'" class="skeleton-table">
            <div class="skeleton-table-header">
                <div v-for="i in 4" :key="i" class="skeleton-table-cell">
                    <div class="shimmer"></div>
                </div>
            </div>
            <div v-for="i in (count || 5)" :key="i" class="skeleton-table-row">
                <div v-for="j in 4" :key="j" class="skeleton-table-cell">
                    <div class="shimmer"></div>
                </div>
            </div>
        </div>

        <!-- 文本骨架 -->
        <div v-else-if="type === 'text'" class="skeleton-text">
            <div v-for="i in (count || 3)" :key="i" class="skeleton-line"
                :style="{ width: `${Math.random() * 30 + 70}%` }">
                <div class="shimmer"></div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.skeleton-wrapper {
    display: block;
}

/* 通用 Shimmer 动画 */
.shimmer {
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: linear-gradient(90deg,
            rgba(255, 255, 255, 0.05) 25%,
            rgba(255, 255, 255, 0.1) 50%,
            rgba(255, 255, 255, 0.05) 75%);
    background-size: 200% 100%;
    animation: shimmer 1.5s infinite;
}

@keyframes shimmer {
    0% {
        background-position: 200% 0;
    }

    100% {
        background-position: -200% 0;
    }
}

/* 图像骨架 */
.skeleton-image {
    position: relative;
    background: rgba(255, 255, 255, 0.05);
    border-radius: 8px;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
}

.skeleton-icon {
    font-size: 48px;
    opacity: 0.3;
    z-index: 1;
}

/* 卡片列表骨架 */
.skeleton-cards {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
    gap: 20px;
}

.skeleton-card {
    background: rgba(255, 255, 255, 0.05);
    border-radius: 12px;
    overflow: hidden;
}

.skeleton-card-image {
    position: relative;
    height: 200px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
}

.skeleton-card-content {
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.skeleton-line {
    position: relative;
    height: 12px;
    background: rgba(255, 255, 255, 0.08);
    border-radius: 4px;
    overflow: hidden;
}

/* 表单骨架 */
.skeleton-form {
    display: flex;
    flex-direction: column;
    gap: 24px;
}

.skeleton-field {
    display: flex;
    flex-direction: column;
    gap: 8px;
}

.skeleton-label {
    position: relative;
    width: 120px;
    height: 16px;
    background: rgba(255, 255, 255, 0.08);
    border-radius: 4px;
    overflow: hidden;
}

.skeleton-label::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: linear-gradient(90deg,
            transparent 25%,
            rgba(255, 255, 255, 0.05) 50%,
            transparent 75%);
    background-size: 200% 100%;
    animation: shimmer 1.5s infinite;
}

.skeleton-input {
    position: relative;
    height: 40px;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    overflow: hidden;
}

/* 表格骨架 */
.skeleton-table {
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    overflow: hidden;
}

.skeleton-table-header {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 1px;
    background: rgba(255, 255, 255, 0.1);
    padding: 12px;
}

.skeleton-table-row {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 1px;
    background: rgba(255, 255, 255, 0.05);
    padding: 12px;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
}

.skeleton-table-cell {
    position: relative;
    height: 20px;
    background: rgba(255, 255, 255, 0.08);
    border-radius: 4px;
    overflow: hidden;
}

/* 文本骨架 */
.skeleton-text {
    display: flex;
    flex-direction: column;
    gap: 12px;
}
</style>