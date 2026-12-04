import { ref, type Ref } from 'vue'
import type { EngineScope, MediaType, TaskType } from '@/features/templates/types'
import { get, post, put, del } from '../../../utils/request'
import { useNotify } from '@/composables/useNotify'

/**
 * 模板发布与草稿管理的 API 调度逻辑
 * 发送完整参数列表（含 hidden 标记），不再过滤隐藏参数
 */
export function useTemplatePublish(
  uploadedWorkflow: Ref<any>,
  frontendWorkflow: Ref<any>,
  exposedParams: Ref<any[]>,
  hiddenParams: Ref<any[]>,
  currentStep: Ref<string>,
  loading: Ref<boolean>,
  topologicalOrder?: Ref<string[]>
) {
  const notify = useNotify()
  const templateName = ref('')
  const templateDescription = ref('')
  const templateTags = ref<string[]>([])
  const editingTemplateId = ref<number | null>(null)
  const draftList = ref<Array<any>>([])
  const showDraftPanel = ref(false)

  // 三级分组
  const engineScope = ref<EngineScope>('local')
  const mediaType = ref<MediaType>('image')
  const taskType = ref<TaskType>('txt2img')
  const modelFamily = ref<string>('')

  /**
   * 加载已有模板进行编辑
   */
  async function loadTemplate(templateId: number) {
    loading.value = true
    try {
      const res = await get<any>(`/api/templates/${templateId}`)
      const template = res.data

      // 新架构：api_workflow / frontend_workflow 独立字段
      let apiWorkflow = template.api_workflow
      let frontendFormat = template.frontend_workflow

      // 兼容旧数据：base_workflow wrapper 格式
      if (!apiWorkflow && template.base_workflow) {
        const workflowData = template.base_workflow
        if (workflowData && typeof workflowData === 'object') {
          if (workflowData.api_format) {
            apiWorkflow = workflowData.api_format
            frontendFormat = workflowData.frontend_format
          } else {
            apiWorkflow = workflowData
          }
        }
      }

      uploadedWorkflow.value = apiWorkflow
      frontendWorkflow.value = frontendFormat

      templateName.value = template.name
      templateDescription.value = template.description || ''
      templateTags.value = template.tags || []
      engineScope.value = template.engine_scope || 'local'
      mediaType.value = template.media_type || 'image'
      taskType.value = template.task_type || 'txt2img'
      modelFamily.value = template.model_family || ''

      // 从 param_schemas 或 exposed_params 恢复参数（含 hidden 标记）
      const defaultSchema = template.param_schemas?.find((s: any) => s.is_default)
      if (defaultSchema) {
        exposedParams.value = defaultSchema.fields || []
      } else if (template.param_schemas?.length > 0) {
        exposedParams.value = template.param_schemas[0].fields || []
      } else {
        exposedParams.value = template.exposed_params || []
      }

      editingTemplateId.value = templateId

      if (topologicalOrder) {
        const topoOrder = template.topological_order || []
        topologicalOrder.value = topoOrder
      }

      sessionStorage.removeItem('scanner_state')

      currentStep.value = 'scan'
    } catch (error: any) {
      console.error('Load template failed:', error)
      notify.error(`加载模板失败: ${error.response?.data?.error || error.message}`)
    } finally {
      loading.value = false
    }
  }

  /**
   * 保存草稿 — 发送完整参数列表（含 hidden 标记）
   */
  async function saveDraft() {
    if (!templateName.value) {
      notify.warning('请填写模板名称')
      return
    }

    loading.value = true
    try {
      await post('/api/templates/draft', {
        name: templateName.value,
        description: templateDescription.value,
        tags: templateTags.value,
        engine_scope: engineScope.value,
        media_type: mediaType.value,
        task_type: taskType.value,
        model_family: modelFamily.value || undefined,
        api_workflow: uploadedWorkflow.value,
        frontend_workflow: frontendWorkflow.value,
        exposed_params: exposedParams.value,
        is_draft: true
      })

      notify.success('草稿保存成功！')
      await loadDraftList()
    } catch (error: any) {
      console.error('Save draft failed:', error)
      notify.error(`保存草稿失败: ${error.response?.data?.error || error.message}`)
    } finally {
      loading.value = false
    }
  }

  async function loadDraftList() {
    try {
      const res = await get<any>('/api/templates/?is_draft=true')
      draftList.value = res.data || []
    } catch (error: any) {
      console.error('加载草稿列表失败:', error)
    }
  }

  function openDraftPanel() {
    showDraftPanel.value = true
    loadDraftList()
  }

  function closeDraftPanel() {
    showDraftPanel.value = false
  }

  async function loadDraft(draftId: number) {
    if (uploadedWorkflow.value && !await notify.confirm('加载草稿', '当前有未保存的工作流，确定要加载草稿吗？')) {
      return
    }
    await loadTemplate(draftId)
    closeDraftPanel()
  }

  async function deleteDraft(draftId: number) {
    try {
      await del(`/api/templates/${draftId}`)
      await loadDraftList()
    } catch (error: any) {
      console.error('删除草稿失败:', error)
      throw error
    }
  }

  /**
   * 发布模板 — 发送完整参数列表（含 hidden 标记）
   */
  async function publishTemplate() {
    if (!templateName.value) {
      notify.warning('请填写模板名称')
      return
    }

    loading.value = true
    try {
      await post('/api/templates/', {
        name: templateName.value,
        description: templateDescription.value,
        tags: templateTags.value,
        engine_scope: engineScope.value,
        media_type: mediaType.value,
        task_type: taskType.value,
        model_family: modelFamily.value || undefined,
        api_workflow: uploadedWorkflow.value,
        frontend_workflow: frontendWorkflow.value,
        exposed_params: exposedParams.value
      })

      notify.success('模板发布成功！')
    } catch (error: any) {
      console.error('Publish failed:', error)
      notify.error(`发布失败: ${error.response?.data?.error || error.message}`)
    } finally {
      loading.value = false
    }
  }

  return {
    templateName,
    templateDescription,
    templateTags,
    engineScope,
    mediaType,
    taskType,
    modelFamily,
    editingTemplateId,
    draftList,
    showDraftPanel,

    loadTemplate,
    saveDraft,
    loadDraftList,
    openDraftPanel,
    closeDraftPanel,
    loadDraft,
    deleteDraft,
    publishTemplate
  }
}
