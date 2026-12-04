// frontend/src/features/scanner/types.ts

export interface WorkflowJSON {
    [nodeId: string]: ComfyNode
}

export interface ComfyNode {
    class_type: string
    inputs: Record<string, any>
    _meta?: {
        title?: string
    }
}

export interface SafetyCheckResult {
    status: 'pass' | 'warning' | 'error'
    missing_nodes: MissingNode[]
    missing_models: MissingModel[]
    missing_plugins: MissingPlugin[]
    vram_estimate: number
    vram_available: number
    suggestions: string[]
}

export interface MissingNode {
    node_id: string
    class_type: string
    suggested_plugin?: string
    install_url?: string
}

export interface MissingModel {
    type: 'checkpoint' | 'lora' | 'vae' | 'controlnet' | 'upscale'
    name: string
    node_id: string
    suggested_source?: string
}

export interface MissingPlugin {
    name: string
    git_url: string
    required_by: string[]
}

export interface ExposedParam {
    id: string
    node_id: string
    field: string
    current_value: any
    suggested_name: string
    suggested_description?: string
    suggested_type: ParamType
    custom_name?: string
    custom_description?: string
    custom_type?: ParamType
    is_basic?: boolean
    min?: number
    max?: number
    step?: number
    options?: Array<{ label: string; value: any }>
}

export type ParamType =
    | 'text'
    | 'textarea'
    | 'number'
    | 'slider'
    | 'select'
    | 'checkbox'
    | 'image'
    | 'seed'

export interface ScanResult {
    safety_check: SafetyCheckResult
    exposed_params: ExposedParam[]
    workflow_info: {
        node_count: number
        has_image_input: boolean
        estimated_time: number
    }
}

export interface TemplateMetadata {
    name: string
    description: string
    category: string
    icon: string
    tags: string[]
    thumbnail?: string
    is_public: boolean
}

export interface PublishPayload {
    metadata: TemplateMetadata
    workflow: WorkflowJSON
    exposed_params: ExposedParam[]
}
