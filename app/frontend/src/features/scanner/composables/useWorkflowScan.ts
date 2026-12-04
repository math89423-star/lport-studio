import { type Ref } from 'vue'
import { post } from '../../../utils/request'
import { useNotify } from '@/composables/useNotify'

/**
 * 工作流扫描逻辑
 * 负责扫描工作流、提取参数、拓扑排序等操作
 */
export function useWorkflowScan(
  uploadedWorkflow: Ref<any>,
  frontendWorkflow: Ref<any>,
  selectedProbe: Ref<number | null>,
  exposedParams: Ref<any[]>,
  topologicalOrder: Ref<string[]>,
  loading: Ref<boolean>
) {
  const notify = useNotify()

  /**
   * 扫描工作流，提取可暴露的参数
   * @returns 返回建议的模板名称（如果有）
   */
  async function scanWorkflowParams(): Promise<string | null> {
    if (!uploadedWorkflow.value || !selectedProbe.value) return null

    loading.value = true
    try {
      const res = await post<any>('/api/templates/scan', {
        workflow: uploadedWorkflow.value,
        gpu_id: selectedProbe.value
      })

      const scanData = res.data

      // 🔧 修复：后端返回的是 api_workflow，需要更新 uploadedWorkflow
      if (scanData.api_workflow) {
        uploadedWorkflow.value = scanData.api_workflow
        console.log('📦 更新 uploadedWorkflow 为 API 格式')
      }

      // 🔧 保存 frontend_workflow 用于 iframe 显示
      // 只在 frontendWorkflow 为空时才设置（避免覆盖用户上传的原始工作流）
      if (!frontendWorkflow.value && scanData.frontend_workflow) {
        console.log('📦 保存 frontendWorkflow 用于 iframe 显示')
        frontendWorkflow.value = scanData.frontend_workflow
      } else if (scanData.format_detected === 'api') {
        // 如果是 API 格式，没有 frontend 版本，清空
        frontendWorkflow.value = null
      }

      // 保存拓扑排序结果
      if (scanData.topological_order && Array.isArray(scanData.topological_order)) {
        topologicalOrder.value = scanData.topological_order
      }

      // 提取暴露的参数（后端返回的是 suggested_params）
      if (scanData.suggested_params && Array.isArray(scanData.suggested_params)) {
        exposedParams.value = scanData.suggested_params.map((param: any) => ({
          key: param.key,
          label: param.label || '',
          type: param.type || '',
          default: param.default,
          inject: param.inject,
          hidden: false,
          min: param.min,
          max: param.max,
          step: param.step,
          options: param.options,
          asset_category: param.asset_category,
          description: param.description,
          group: param.group,
          display_order: param.display_order
        }))
      }

      console.log('扫描结果:', scanData)
      console.log('提取的参数:', exposedParams.value)
      console.log('拓扑排序:', topologicalOrder.value)
      console.log('更新后的 workflow keys:', Object.keys(uploadedWorkflow.value || {}))

      // 返回建议的模板名称
      return scanData.suggested_name || null

    } catch (error: any) {
      console.error('Scan workflow failed:', error)
      notify.error(`扫描工作流失败: ${error.response?.data?.error || error.message}`)
      return null
    } finally {
      loading.value = false
    }
  }

  return {
    scanWorkflowParams
  }
}
