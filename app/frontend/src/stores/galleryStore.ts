// frontend/src/stores/galleryStore.ts
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { get, del, API_BASE } from '../utils/request'

export const useGalleryStore = defineStore('gallery', () => {
  const galleryHistory = ref<any[]>([])
  const currentImageUrl = ref<string>('')
  const currentImageDetails = ref<any>(null)

  const clearGallery = () => {
    galleryHistory.value = []
    currentImageUrl.value = ''
    currentImageDetails.value = null
  }

  const fetchHistory = async () => {
    try {
      const data = await get<any>('/api/generate/history')
      galleryHistory.value = data.data.map((item: any) => ({
           id: item.id,
           taskId: item.id, 
           userRating: item.user_rating || 0, // 历史评分 (-1, 0, 1)
           url: item.image_url.startsWith('http') ? item.image_url : `${API_BASE}${item.image_url}`,
           params: item.params || {},
           workflow_data: item.workflow_data || {},
           time: new Date(item.created_at).toLocaleString(),
           prompt: item.prompt,
           negative_prompt: item.negative_prompt, 
           task_type: item.task_type,
           base_model: item.base_model,
           gpu_id: item.gpu_id,
           ai_tags: item.ai_tags
        }))
        // 默认选中第一张图展示
        if (galleryHistory.value.length > 0 && !currentImageUrl.value) {
            currentImageUrl.value = galleryHistory.value[0].url
            currentImageDetails.value = galleryHistory.value[0]
        }
    } catch (e) {
      console.error('获取知识库历史记录失败', e)
    }
  }

  const removeFromHistory = async (index: number) => {
    const item = galleryHistory.value[index]
    
    // 发送异步请求给后端，进行物理图片销毁和数据库软删除打标
    if (item && item.url) {
      try {
        const urlObj = new URL(item.url)
        const pathParts = urlObj.pathname.split('/')
        const filename = pathParts[pathParts.length - 1]
        
        if (filename) {
          try {
            await del(`/api/generate/image/${filename}`)
          } catch { console.warn("后台图片软删除/物理销毁失败") }
        }
      } catch(e) {
        console.error("请求销毁图片通讯失败", e)
      }
    }
    galleryHistory.value.splice(index, 1)
    
    if (galleryHistory.value.length === 0) {
        currentImageUrl.value = ''
        currentImageDetails.value = null
    } else if (index === 0 || currentImageUrl.value === item?.url) {
        currentImageUrl.value = galleryHistory.value[0].url
        currentImageDetails.value = galleryHistory.value[0]
    }
  }

  const addImage = (url: string, params: any = {}, taskId?: string) => {
    currentImageUrl.value = url
    galleryHistory.value.unshift({ 
        url, 
        params,
        taskId,            
        userRating: 0,     // 初始化当前图的评分为 0
        time: new Date().toLocaleTimeString() 
    })
    setTimeout(() => {
        fetchHistory()
    }, 1000)
  }

  return {
    galleryHistory, currentImageUrl, currentImageDetails,
    clearGallery, removeFromHistory, addImage, fetchHistory
  }
})