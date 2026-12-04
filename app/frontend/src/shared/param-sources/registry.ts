import type { ProviderDefinition } from './types'

const registry = new Map<string, ProviderDefinition[]>()

export function registerParamSource(portType: string, provider: ProviderDefinition): void {
  const list = registry.get(portType) || []
  // Dedup: HMR may re-evaluate side-effect imports, causing duplicate registrations
  const existing = list.findIndex(p => p.id === provider.id)
  if (existing >= 0) {
    list[existing] = provider  // replace with latest version
  } else {
    list.push(provider)
  }
  registry.set(portType, list)
}

export function getParamSources(portType: string): ProviderDefinition[] {
  return registry.get(portType) || []
}
