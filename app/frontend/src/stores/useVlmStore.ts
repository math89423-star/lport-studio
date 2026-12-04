import { ref } from 'vue'
import { defineStore } from 'pinia'

/** 全局 VLM 开关 — 控制上传图片时是否启用 VLM 解析 */
export const useVlmStore = defineStore('vlm', () => {
  const vlmEnabled = ref(localStorage.getItem('vlm_enabled') === 'true')

  function setVlmEnabled(enabled: boolean) {
    vlmEnabled.value = enabled
    localStorage.setItem('vlm_enabled', String(enabled))
  }

  return { vlmEnabled, setVlmEnabled }
})
