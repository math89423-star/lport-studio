// features/settings/composables/useSettings.ts
import { ref } from 'vue'
import type { AIConfig, ProbeConfig, ThemeConfig, SecurityConfig, SystemConfig, SettingsTab, DiscoveredProbe } from '../types'
import { get, post, put, del } from '@/utils/request'

export function useSettings() {
  const activeTab = ref<SettingsTab>('llm')
  const loading = ref(false)
  const saving = ref(false)

  const aiConfig = ref<AIConfig>({
    provider: 'openai',
    provider_name: '',
    api_key: '',
    api_base: '',
    model: 'gpt-4',
    custom_model_name: '',
    temperature: 0.7,
    token_budget_cap: null,
    reasoning_effort: null,
    enabled: true
  })

  const aiConfigs = ref<AIConfig[]>([])
  const vlmConfigs = ref<AIConfig[]>([])
  const editingConfig = ref<AIConfig | undefined>(undefined)
  const showConfigForm = ref(false)
  const configFormKey = ref(0)

  const probeConfigs = ref<ProbeConfig[]>([])
  const discovering = ref(false)
  const discoveredProbes = ref<DiscoveredProbe[]>([])

  /**
   * @deprecated 主题管理已迁移到 useThemeStore (Pinia store)。
   * 此处保留 themeConfig ref 仅供向后兼容，新代码请使用 useThemeStore。
   */
  const themeConfig = ref<ThemeConfig>({
    mode: 'dark',
    primary_color: '#00f0ff',
    accent_color: '#a855f7',
    font_size: 'medium',
    compact_mode: false,
    animations_enabled: true
  })

  const securityConfig = ref<SecurityConfig>({
    enable_auth: false,
    session_timeout: 3600,
    max_login_attempts: 5,
    ip_whitelist: [],
    enable_audit_log: true,
    enable_2fa: false
  })

  const systemConfig = ref<SystemConfig>({
    app_mode: 'desktop',
    output_dir: '/app/outputs',
    max_history_items: 1000,
    auto_cleanup_days: 30,
    enable_telemetry: true,
    log_level: 'info'
  })

  const setActiveTab = (tab: SettingsTab) => {
    activeTab.value = tab
  }

  const loadAIConfig = async () => {
    try {
      loading.value = true
      const data = await get<any>('/api/settings/llm')
      aiConfig.value = data.data
    } catch (e) {
      console.error('Failed to load AI config', e)
    } finally {
      loading.value = false
    }
  }

  const loadAIConfigs = async () => {
    try {
      loading.value = true
      const data = await get<any>('/api/settings/llm/')
      // 后端根据 APP_MODE 返回单个对象(toC)或数组(toB)
      aiConfigs.value = Array.isArray(data.data) ? data.data : [data.data]
    } catch (e) {
      console.error('Failed to load AI configs', e)
      aiConfigs.value = []
    } finally {
      loading.value = false
    }
  }

  const saveAIConfig = async () => {
    try {
      saving.value = true
      await post('/api/settings/llm', aiConfig.value)
      return { success: true, message: '保存成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    } finally {
      saving.value = false
    }
  }

  const saveAIConfigItem = async (config: AIConfig) => {
    try {
      saving.value = true
      const payload = {
        ...config,
        base_url: config.api_base,  // 前端 api_base -> 后端 base_url
        model_name: config.model,    // 前端 model -> 后端 model_name
      }

      if (config.id) {
        await put(`/api/settings/llm/${config.id}`, payload)
      } else {
        await post('/api/settings/llm', payload)
      }

      await loadAIConfigs()
      return { success: true, message: '保存成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    } finally {
      saving.value = false
    }
  }

  const deleteAIConfig = async (id: number | string) => {
    try {
      await del(`/api/settings/llm/${id}`)
      await loadAIConfigs()
      return { success: true, message: '删除成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const setDefaultAIConfig = async (id: number | string) => {
    try {
      await post(`/api/settings/llm/${id}/default`)
      await loadAIConfigs()
      return { success: true, message: '已设为默认配置' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const deactivateAIConfig = async (id: number | string) => {
    try {
      await post(`/api/settings/llm/${id}/deactivate`)
      await loadAIConfigs()
      return { success: true, message: '已取消激活' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  // ── VLM 配置 API（独立端点 /api/settings/vlm）──
  const loadVLMConfigs = async () => {
    try {
      loading.value = true
      const data = await get<any>('/api/settings/vlm/')
      vlmConfigs.value = Array.isArray(data.data) ? data.data : []
    } catch (e) {
      console.error('Failed to load VLM configs', e)
      vlmConfigs.value = []
    } finally {
      loading.value = false
    }
  }

  const saveVLMConfigItem = async (config: AIConfig) => {
    try {
      saving.value = true
      const payload = {
        ...config,
        base_url: config.api_base,
        model_name: config.model,
      }
      if (config.id) {
        await put(`/api/settings/vlm/${config.id}`, payload)
      } else {
        await post('/api/settings/vlm', payload)
      }
      await loadVLMConfigs()
      return { success: true, message: '保存成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    } finally {
      saving.value = false
    }
  }

  const deleteVLMConfig = async (id: number | string) => {
    try {
      await del(`/api/settings/vlm/${id}`)
      await loadVLMConfigs()
      return { success: true, message: '删除成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const setDefaultVLMConfig = async (id: number | string) => {
    try {
      await post(`/api/settings/vlm/${id}/default`)
      await loadVLMConfigs()
      return { success: true, message: '已设为默认配置' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const deactivateVLMConfig = async (id: number | string) => {
    try {
      await post(`/api/settings/vlm/${id}/deactivate`)
      await loadVLMConfigs()
      return { success: true, message: '已取消激活' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const openConfigForm = (config?: Partial<AIConfig>) => {
    editingConfig.value = config ? { ...config } as AIConfig : undefined
    configFormKey.value++
    showConfigForm.value = true
  }

  const closeConfigForm = () => {
    editingConfig.value = undefined
    showConfigForm.value = false
  }

  const testAIConnection = async (mode: 'llm' | 'vlm' = 'llm') => {
    try {
      const payload = {
        api_key: aiConfig.value.api_key,
        api_base: aiConfig.value.api_base,
        model: aiConfig.value.model,
        provider: aiConfig.value.provider,
        // 编辑态 key 栏是掩码占位：带上行 id，后端回落库里已存 key 再测
        ...(aiConfig.value.id !== undefined ? { config_id: aiConfig.value.id } : {}),
      }

      const endpoint = mode === 'vlm' ? '/api/settings/vlm/test' : '/api/settings/llm/test'
      const modeLabel = mode === 'vlm' ? 'VLM' : 'LLM'

      console.log(`🔍 [testAIConnection] mode=${mode}, 发送请求:`, payload)

      const data = await post<any>(endpoint, payload)

      console.log('🔍 [testAIConnection] 响应数据:', data)

      if (data.message === 'success') {
        return { success: true, message: `连接成功！${modeLabel} 响应正常` }
      } else {
        return { success: false, message: data.error || '测试失败' }
      }
    } catch (e: any) {
      console.error('🔍 [testAIConnection] 异常:', e)
      return { success: false, message: '连接失败: ' + e.message }
    }
  }

  const loadProbeConfigs = async () => {
    try {
      loading.value = true
      const data = await get<any>('/api/settings/gpu')
      console.log('🔍 探针配置数据:', data.data)
      probeConfigs.value = data.data
    } catch (e) {
      console.error('Failed to load probe configs', e)
    } finally {
      loading.value = false
    }
  }

  const saveProbeConfig = async (config: ProbeConfig) => {
    try {
      const payload = {
        name: config.name,
        url: config.url,
        engine_type: config.engine_type || 'comfyui',
        description: config.description || '',
        models_path: config.models_path || null,
        custom_nodes_path: config.custom_nodes_path || null
      }

      const data = config.id
        ? await put<any>(`/api/settings/gpu/${config.id}`, payload)
        : await post<any>('/api/settings/gpu', payload)

      await loadProbeConfigs()

      if (data.warning) {
        return {
          success: true,
          message: `配置已保存，但 ComfyUI 实例离线。${data.warning}`
        }
      }

      return { success: true, message: '保存成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const deleteProbeConfig = async (id: number | string) => {
    try {
      await del(`/api/settings/gpu/${id}`)
      await loadProbeConfigs()
      return { success: true, message: '删除成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const setDefaultProbeConfig = async (id: number | string) => {
    try {
      await post(`/api/settings/gpu/set-default/${id}`)
      await loadProbeConfigs()
      return { success: true, message: '已设为默认实例' }
    } catch (e: any) {
      return { success: false, message: e.message }
    }
  }

  const discoverProbes = async () => {
    try {
      discovering.value = true
      const data = await post<any>('/api/probes/discover')
      console.log('🔍 扫描结果:', data)
      discoveredProbes.value = data.data || []
      const count = (data.data || []).length

      if (count > 0) {
        const probesList = discoveredProbes.value.map((p: any) =>
          `- ${p.name} (${p.url})`
        ).join('\n')

        const shouldAdd = confirm(`发现 ${count} 个探针：\n\n${probesList}\n\n是否将这些探针添加到系统中？`)

        if (shouldAdd) {
          for (const probe of discoveredProbes.value) {
            try {
              await post('/api/settings/gpu', {
                name: probe.name,
                url: probe.url,
                engine_type: 'comfyui',
                is_active: true
              })
            } catch (e) {
              console.error(`添加探针 ${probe.name} 失败:`, e)
            }
          }

          await loadProbeConfigs()
          return { success: true, message: `已添加 ${count} 个探针` }
        }
      }

      return { success: true, message: `发现 ${count} 个探针` }
    } catch (e: any) {
      console.error('扫描失败:', e)
      return { success: false, message: e.message }
    } finally {
      discovering.value = false
    }
  }

  const loadThemeConfig = async () => {
    try {
      loading.value = true
      const data = await get<any>('/api/settings/theme')
      themeConfig.value = data.data
    } catch (e) {
      console.error('Failed to load theme config', e)
    } finally {
      loading.value = false
    }
  }

  const saveThemeConfig = async () => {
    try {
      saving.value = true
      await post('/api/settings/theme', themeConfig.value)
      applyTheme()
      return { success: true, message: '保存成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    } finally {
      saving.value = false
    }
  }

  /**
   * @deprecated 使用 useThemeStore.setTheme() 替代。
   */
  const applyTheme = () => {
    import('@/stores/themeStore').then(({ useThemeStore }) => {
      const t = themeConfig.value.mode === 'dark' ? 'dark' : 'light'
      useThemeStore().setTheme(t)
    })
  }

  const loadSecurityConfig = async () => {
    try {
      loading.value = true
      const data = await get<any>('/api/settings/security')
      securityConfig.value = data.data
    } catch (e) {
      console.error('Failed to load security config', e)
    } finally {
      loading.value = false
    }
  }

  const saveSecurityConfig = async () => {
    try {
      saving.value = true
      await post('/api/settings/security', securityConfig.value)
      return { success: true, message: '保存成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    } finally {
      saving.value = false
    }
  }

  const loadSystemConfig = async () => {
    try {
      loading.value = true
      const data = await get<any>('/api/settings/system')
      systemConfig.value = data.data
    } catch (e) {
      console.error('Failed to load system config', e)
    } finally {
      loading.value = false
    }
  }

  const saveSystemConfig = async () => {
    try {
      saving.value = true
      await post('/api/settings/system', systemConfig.value)
      return { success: true, message: '保存成功' }
    } catch (e: any) {
      return { success: false, message: e.message }
    } finally {
      saving.value = false
    }
  }

  return {
    activeTab, loading, saving,
    aiConfig, aiConfigs, vlmConfigs, editingConfig, showConfigForm, configFormKey,
    probeConfigs, discovering, discoveredProbes,
    themeConfig, securityConfig, systemConfig,
    setActiveTab, loadAIConfig, loadAIConfigs, saveAIConfig,
    saveAIConfigItem, deleteAIConfig, setDefaultAIConfig, deactivateAIConfig,
    loadVLMConfigs, saveVLMConfigItem, deleteVLMConfig, setDefaultVLMConfig, deactivateVLMConfig,
    openConfigForm, closeConfigForm, testAIConnection,
    loadProbeConfigs, saveProbeConfig, deleteProbeConfig,
    setDefaultProbeConfig, discoverProbes,
    loadThemeConfig, saveThemeConfig, applyTheme,
    loadSecurityConfig, saveSecurityConfig,
    loadSystemConfig, saveSystemConfig
  }
}
