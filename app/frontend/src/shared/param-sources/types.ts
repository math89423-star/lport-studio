import type { Component } from 'vue'

export interface ProviderContext {
  paramName: string
  portType: string
  hostType: 'pipeline' | 'workbench'
  siblingValues: Record<string, any>
  sourceImage: string | null
}

export interface ProviderProps {
  modelValue: string | null
  context: ProviderContext
  disabled: boolean
}

export interface ProviderDefinition {
  id: string
  label: string
  icon: string
  component: Component
  isAvailable(ctx: ProviderContext): { ok: boolean; reason?: string }
}
