<!-- C4.1 — CharacterResolutionPanel.vue
     Blueprint ref: §C4.1

     Parent panel that combines CharacterSelectorInput with per-character
     resolution status display. Used in Anima final node / Copilot input area. -->
<script setup lang="ts">
import CharacterSelectorInput from './CharacterSelectorInput.vue'
import type {
  CharacterResolutionUIState,
  UserResolutionDecision,
} from '@/core/types/character-resolution'

interface Props {
  modelValue?: string
  placeholder?: string
  disabled?: boolean
}

interface Emits {
  (e: 'update:modelValue', value: string): void
  (e: 'resolve', state: CharacterResolutionUIState, decision: UserResolutionDecision): void
  (e: 'preview', states: CharacterResolutionUIState[]): void
}

defineProps<Props>()
const emit = defineEmits<Emits>()
</script>

<template>
  <div class="resolution-panel">
    <CharacterSelectorInput
      :model-value="modelValue || ''"
      :placeholder="placeholder"
      :disabled="disabled"
      @update:model-value="(v: string) => emit('update:modelValue', v)"
      @resolve="(state: CharacterResolutionUIState, decision: UserResolutionDecision) => emit('resolve', state, decision)"
      @preview="(states: CharacterResolutionUIState[]) => emit('preview', states)"
    />
  </div>
</template>

<style scoped>
.resolution-panel {
  width: 100%;
}
</style>
