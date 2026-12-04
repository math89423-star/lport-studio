/**
 * 节点重命名逻辑（从 PipelineCustomNode.vue 抽离）
 */
import { ref, nextTick } from 'vue'

export function useNodeRename(
  getLabel: () => string,
  onRename: (newName: string) => void,
) {
  const isRenaming = ref(false)
  const renamingValue = ref('')
  const renameInput = ref<HTMLInputElement | null>(null)

  function startRename(ev: MouseEvent) {
    ev.stopPropagation()
    isRenaming.value = true
    renamingValue.value = getLabel()
    nextTick(() => {
      renameInput.value?.focus()
      renameInput.value?.select()
    })
  }

  function finishRename() {
    if (isRenaming.value && renamingValue.value.trim() && renamingValue.value !== getLabel()) {
      onRename(renamingValue.value.trim())
    }
    isRenaming.value = false
  }

  function cancelRename() {
    isRenaming.value = false
    renamingValue.value = ''
  }

  function onRenameKeydown(ev: KeyboardEvent) {
    if (ev.key === 'Enter') {
      ev.preventDefault()
      finishRename()
    } else if (ev.key === 'Escape') {
      ev.preventDefault()
      cancelRename()
    }
  }

  return {
    isRenaming,
    renamingValue,
    renameInput,
    startRename,
    finishRename,
    cancelRename,
    onRenameKeydown,
  }
}
