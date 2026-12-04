<script setup lang="ts">
import { ref, watch } from 'vue'
import { useToast } from '@/core/composables/useToast'

interface Props {
  visible: boolean
  currentParams: Record<string, any>
}

interface Emits {
  (e: 'close'): void
  (e: 'save', data: {
    name: string
    description: string
    tags: string[]
    thumbnailUrl?: string
    isDefault: boolean
  }): void
}

const { warning: toastWarning } = useToast()

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const name = ref('')
const description = ref('')
const tags = ref<string[]>([])
const tagInput = ref('')
const thumbnailUrl = ref<string>()
const isDefault = ref(false)
const thumbnailFile = ref<File>()

watch(() => props.visible, (visible) => {
  if (visible) {
    // 重置表单
    name.value = ''
    description.value = ''
    tags.value = []
    tagInput.value = ''
    thumbnailUrl.value = undefined
    isDefault.value = false
    thumbnailFile.value = undefined
  }
})

function addTag() {
  const tag = tagInput.value.trim()
  if (!tag) return

  if (tags.value.includes(tag)) {
    toastWarning('标签已存在')
    return
  }

  if (tags.value.length >= 6) {
    toastWarning('最多只能添加 6 个标签')
    return
  }

  tags.value.push(tag)
  tagInput.value = ''
}

function removeTag(index: number) {
  tags.value.splice(index, 1)
}

function handleThumbnailChange(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (file) {
    thumbnailFile.value = file
    thumbnailUrl.value = URL.createObjectURL(file)
  }
}

async function handleSave() {
  if (!name.value.trim()) {
    toastWarning('请输入预设名称')
    return
  }

  emit('save', {
    name: name.value.trim(),
    description: description.value.trim(),
    tags: tags.value,
    thumbnailUrl: thumbnailUrl.value,
    isDefault: isDefault.value
  })
}
</script>

<template>
  <div v-if="visible" class="dialog-overlay" @click="emit('close')">
    <div class="dialog-content" @click.stop>
      <div class="dialog-header">
        <h3>保存为预设</h3>
        <button class="close-btn" @click="emit('close')">×</button>
      </div>

      <div class="dialog-body">
        <div class="form-group">
          <label>预设名称 *</label>
          <input
            v-model="name"
            type="text"
            placeholder="例如：写实风格"
            class="form-input"
          />
        </div>

        <div class="form-group">
          <label>描述</label>
          <textarea
            v-model="description"
            placeholder="描述这个预设的特点..."
            class="form-textarea"
            rows="3"
          ></textarea>
        </div>

        <div class="form-group">
          <label>标签（最多 6 个）</label>
          <div class="tags-input">
            <div v-if="tags.length" class="tags-list">
              <span
                v-for="(tag, idx) in tags"
                :key="idx"
                class="tag"
              >
                {{ tag }}
                <button class="tag-remove" @click="removeTag(idx)">×</button>
              </span>
            </div>
            <div class="tag-input-row">
              <input
                v-model="tagInput"
                type="text"
                placeholder="输入标签后按回车"
                class="tag-input"
                @keydown.enter.prevent="addTag"
                :disabled="tags.length >= 6"
              />
              <button
                class="add-tag-btn"
                @click="addTag"
                :disabled="tags.length >= 6 || !tagInput.trim()"
              >
                添加
              </button>
            </div>
          </div>
        </div>

        <div class="form-group">
          <label>缩略图</label>
          <div class="thumbnail-upload">
            <div v-if="thumbnailUrl" class="thumbnail-preview">
              <img :src="thumbnailUrl" alt="预览" />
              <button class="remove-thumb" @click="thumbnailUrl = undefined">×</button>
            </div>
            <label v-else class="upload-btn">
              <input
                type="file"
                accept="image/*"
                style="display: none"
                @change="handleThumbnailChange"
              />
              <span>+ 上传图片</span>
            </label>
          </div>
        </div>

        <div class="form-group">
          <label class="checkbox-label">
            <input v-model="isDefault" type="checkbox" />
            <span>设为默认预设</span>
          </label>
        </div>
      </div>

      <div class="dialog-footer">
        <button class="btn-secondary" @click="emit('close')">取消</button>
        <button class="btn-primary" @click="handleSave">保存</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dialog-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
  padding: 20px;
}

.dialog-content {
  background: rgba(30, 30, 40, 0.98);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  width: 100%;
  max-width: 500px;
  max-height: 80vh;
  display: flex;
  flex-direction: column;
  box-shadow: var(--shadow-2xl);
}

.dialog-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.dialog-header h3 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.9);
}

.close-btn {
  width: 32px;
  height: 32px;
  border: none;
  background: rgba(255, 255, 255, 0.05);
  border-radius: 6px;
  color: rgba(255, 255, 255, 0.6);
  font-size: 24px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}

.close-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.9);
}

.dialog-body {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
}

.form-group {
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  font-size: 13px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.7);
  margin-bottom: 8px;
}

.form-input,
.form-textarea {
  width: 100%;
  padding: 10px 12px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  color: rgba(255, 255, 255, 0.9);
  font-size: 14px;
  transition: all 0.2s;
}

.form-input:focus,
.form-textarea:focus {
  outline: none;
  border-color: rgba(102, 126, 234, 0.5);
  background: rgba(255, 255, 255, 0.08);
}

.form-textarea {
  resize: vertical;
  font-family: inherit;
}

.tags-input {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tags-list {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  background: rgba(102, 126, 234, 0.15);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 6px;
  font-size: 13px;
  color: #667eea;
}

.tag-remove {
  background: none;
  border: none;
  color: inherit;
  font-size: 16px;
  cursor: pointer;
  padding: 0;
  line-height: 1;
}

.tag-input-row {
  display: flex;
  gap: 8px;
}

.tag-input {
  flex: 1;
  padding: 8px 12px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  color: rgba(255, 255, 255, 0.9);
  font-size: 13px;
}

.tag-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.add-tag-btn {
  padding: 8px 16px;
  background: rgba(102, 126, 234, 0.1);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 6px;
  color: #667eea;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.add-tag-btn:hover:not(:disabled) {
  background: rgba(102, 126, 234, 0.2);
}

.add-tag-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.thumbnail-upload {
  display: flex;
  align-items: center;
  gap: 12px;
}

.thumbnail-preview {
  position: relative;
  width: 120px;
  height: 120px;
}

.thumbnail-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: 8px;
}

.remove-thumb {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 24px;
  height: 24px;
  background: rgba(0, 0, 0, 0.6);
  border: none;
  border-radius: 4px;
  color: white;
  font-size: 18px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}

.upload-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 120px;
  height: 120px;
  background: rgba(255, 255, 255, 0.03);
  border: 2px dashed rgba(255, 255, 255, 0.2);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.5);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.upload-btn:hover {
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(102, 126, 234, 0.5);
  color: #667eea;
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}

.checkbox-label input[type="checkbox"] {
  width: 18px;
  height: 18px;
  cursor: pointer;
}

.dialog-footer {
  padding: 16px 24px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

.btn-primary,
.btn-secondary {
  padding: 10px 24px;
  border-radius: 6px;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-primary {
  background: #667eea;
  border: none;
  color: white;
}

.btn-primary:hover {
  background: #5568d3;
}

.btn-secondary {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.7);
}

.btn-secondary:hover {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.9);
}
</style>
