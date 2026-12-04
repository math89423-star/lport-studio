import { ref, computed } from 'vue'

export function usePendingEdits() {
  const pendingEdits = ref<Map<string, string>>(new Map())
  const hasPendingEdits = computed(() => pendingEdits.value.size > 0)

  function addEdit(key: string, value: string) {
    pendingEdits.value.set(key, value)
    pendingEdits.value = new Map(pendingEdits.value)
  }

  function removeEdit(key: string) {
    pendingEdits.value.delete(key)
    pendingEdits.value = new Map(pendingEdits.value)
  }

  function clearAll() {
    pendingEdits.value.clear()
    pendingEdits.value = new Map(pendingEdits.value)
  }

  function getEdit(key: string): string | undefined {
    return pendingEdits.value.get(key)
  }

  function hasEdit(key: string): boolean {
    return pendingEdits.value.has(key)
  }

  function getAllEdits(): Record<string, string> {
    const result: Record<string, string> = {}
    for (const [k, v] of pendingEdits.value) {
      result[k] = v
    }
    return result
  }

  return {
    pendingEdits,
    hasPendingEdits,
    addEdit,
    removeEdit,
    clearAll,
    getEdit,
    hasEdit,
    getAllEdits
  }
}
