// frontend/src/features/workbench/composables/useTemplateManagement.ts

import { ref, computed } from 'vue'
import type { Template } from '../types'
import { get } from '../../../utils/request'

export function useTemplateManagement() {
    const templates = ref<Template[]>([])
    const selectedTemplate = ref<Template | null>(null)
    const loading = ref(false)
    const searchQuery = ref('')
    const categoryFilter = ref<string>('all')

    // 加载模板列表
    async function loadTemplates() {
        loading.value = true
        try {
            const data = await get<any>('/api/templates/catalog')
            templates.value = data.data || []
        } catch (error) {
            console.error('Failed to load templates:', error)
            templates.value = []
        } finally {
            loading.value = false
        }
    }

    // 过滤后的模板列表
    const filteredTemplates = computed(() => {
        let result = templates.value

        // 分类过滤
        if (categoryFilter.value !== 'all') {
            result = result.filter(t => t.category === categoryFilter.value)
        }

        // 搜索过滤
        if (searchQuery.value) {
            const query = searchQuery.value.toLowerCase()
            result = result.filter(t =>
                t.name.toLowerCase().includes(query) ||
                t.description.toLowerCase().includes(query)
            )
        }

        return result
    })

    // 分类列表
    const categories = computed(() => {
        const cats = new Set(templates.value.map(t => t.category))
        return ['all', ...Array.from(cats)]
    })

    // 选择模板
    function selectTemplate(template: Template) {
        selectedTemplate.value = template
    }

    // 清除选择
    function clearSelection() {
        selectedTemplate.value = null
    }

    return {
        templates,
        selectedTemplate,
        loading,
        searchQuery,
        categoryFilter,
        filteredTemplates,
        categories,
        loadTemplates,
        selectTemplate,
        clearSelection
    }
}
