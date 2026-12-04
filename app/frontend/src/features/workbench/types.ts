// frontend/src/features/workbench/types.ts

export interface Template {
    id: string
    name: string
    description: string
    category: string
    icon: string
    thumbnail: string | null
    is_builtin: boolean
    requires_image: boolean
    estimated_time_sec: number
    exposed_params: ParamDefinition[]
    topological_order?: string[]
    avg_rating: number
    success_rate: number
    total_uses: number
}

export interface ParamDefinition {
    key: string
    label: string
    type: string
    description?: string
    default?: any
    min?: number
    max?: number
    step?: number
    options?: string[] | Array<{ label: string; value: any }>
    inject?: Array<{ node_id: string; field: string; class_type?: string }>
    group?: string
    display_order?: number
    hidden?: boolean
    semantic_role?: string
}

export interface Task {
    id: string
    template_id: string
    template_name: string
    params: Record<string, any>
    status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
    progress: number
    probe_id: string
    created_at: number
    started_at?: number
    completed_at?: number
    error_message?: string
    result?: TaskResult
}

export interface TaskResult {
    image_url: string
    duration: number
    metadata?: Record<string, any>
}

export interface Probe {
    id: string
    name: string
    status: 'online' | 'offline' | 'busy'
    vram_total: number
    vram_used: number
    vram_free: number
    gpu_name: string
    current_tasks: number
    max_concurrent: number
}

export interface BatchParams {
    template_id: string
    params_list: Array<Record<string, any>>
    probe_id: string | 'auto'
    priority?: number
}
