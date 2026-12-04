/**
 * AIConfigForm 模型列表拉取单测
 * 锁死两件事:
 *   1. 后端 envelope {"message","data":{"models"}} 被正确解包 → 模型字段渲染为 <select> 下拉, 而不是文本框
 *   2. 后端返回的 error 原样展示, 不再被抹平成「供应商返回了空模型列表」
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import AIConfigForm from '../AIConfigForm.vue'
import { post } from '@/utils/request'
import type { AIConfig } from '../../types'

vi.mock('@/utils/request', () => ({
  post: vi.fn(),
}))

const mockedPost = vi.mocked(post)

function makeConfig(over: Partial<AIConfig> = {}): AIConfig {
  return {
    id: 2,
    name: 'opencode',
    provider: 'opencode' as AIConfig['provider'],
    api_key: '••••••••',
    api_base: 'https://opencode.ai/zen/go/v1',
    model: 'muse-spark-1.3-contributor',
    temperature: 0.7,
    enabled: true,
    ...over,
  }
}

async function mountAndFetch(cfg: AIConfig) {
  const wrapper = mount(AIConfigForm, { props: { config: cfg, mode: 'llm' } })
  await flushPromises()
  const btn = wrapper.findAll('button').find(b => b.text().includes('获取模型列表'))
  expect(btn, '「获取模型列表」按钮必须存在（opencode 支持目录拉取）').toBeTruthy()
  await btn!.trigger('click')
  await flushPromises()
  return wrapper
}

describe('AIConfigForm 模型列表', () => {
  beforeEach(() => {
    mockedPost.mockReset()
  })

  it('解包 data.models 后渲染下拉选择', async () => {
    mockedPost.mockResolvedValue({
      message: 'success',
      data: {
        provider: 'opencode',
        models: [
          { id: 'muse-spark-1.3-contributor', context_window: null },
          { id: 'deepseek-v4.1-flash', context_window: 131072 },
        ],
      },
    })

    const wrapper = await mountAndFetch(makeConfig())

    const select = wrapper.find('select')
    expect(select.exists(), '拉取成功后模型字段必须是 <select> 下拉').toBe(true)
    const texts = select.findAll('option').map(o => o.text())
    expect(texts.some(t => t.includes('muse-spark-1.3-contributor'))).toBe(true)
    expect(texts.some(t => t.includes('deepseek-v4.1-flash'))).toBe(true)
    // 选项只列模型名，不带窗口后缀
    expect(texts.some(t => t.includes('128K'))).toBe(false)
    // 原文本框已让位给下拉
    expect(wrapper.find('input[placeholder*="输入模型名称"]').exists()).toBe(false)
    // 表单不再暴露上下文窗口配置
    expect(wrapper.text()).not.toContain('最大上下文窗口')
  })

  it('编辑态把 config_id 一起带上（后端据此回落已存 Key）', async () => {
    mockedPost.mockResolvedValue({ message: 'success', data: { provider: 'opencode', models: [{ id: 'muse-spark-1.3-contributor', context_window: null }] } })

    await mountAndFetch(makeConfig())

    expect(mockedPost).toHaveBeenCalledTimes(1)
    const [url, body] = mockedPost.mock.calls[0] as [string, Record<string, unknown>]
    expect(url).toBe('/api/settings/llm/models')
    expect(body.provider).toBe('opencode')
    expect(body.config_id).toBe(2)
  })

  it('后端 error 原样展示，不伪装成空列表', async () => {
    mockedPost.mockResolvedValue({ message: 'error', error: 'HTTP 401: Invalid credential' })

    const wrapper = await mountAndFetch(makeConfig())

    expect(wrapper.text()).toContain('HTTP 401: Invalid credential')
    expect(wrapper.text()).not.toContain('供应商返回了空模型列表')
    // 拉取失败 → 退回文本框（此时页面上只剩「推理用力」那个 select）
    expect(wrapper.findAll('select').some(s => s.text().includes('请选择模型'))).toBe(false)
    expect(wrapper.find('input[placeholder*="muse-spark"]').exists()).toBe(true)
  })
})

describe('AIConfigForm VLM 模型列表', () => {
  beforeEach(() => {
    mockedPost.mockReset()
  })

  // VLM 页：后端目录已覆盖的供应商都能出下拉
  // （gemini 需 Google 原生协议、nano_banana 端点未定、llama 是本地 gguf —— 都不在目录内，保持文本框）
  const cases: Array<[string, string, string]> = [
    ['gpt4v', 'openai_compatible', 'https://api.openai.com/v1'],
    ['claude', 'anthropic', 'https://api.anthropic.com/v1'],
    ['deepseek', 'deepseek', 'https://api.deepseek.com/v1'],
    ['opencode', 'opencode', 'https://opencode.ai/zen/go/v1'],
  ]

  it.each(cases)('%s → 目录 %s 且渲染下拉', async (provider, catalog, _base) => {
    mockedPost.mockResolvedValue({
      message: 'success',
      data: { provider: catalog, models: [{ id: `${provider}-model-a`, context_window: 128000 }] },
    })

    const wrapper = mount(AIConfigForm, {
      props: { config: makeConfig({ provider: provider as AIConfig['provider'], model: `${provider}-model-a` }), mode: 'vlm' },
    })
    await flushPromises()
    const btn = wrapper.findAll('button').find(b => b.text().includes('获取模型列表'))
    expect(btn, `VLM 页 ${provider} 必须有「获取模型列表」按钮`).toBeTruthy()
    await btn!.trigger('click')
    await flushPromises()

    const [url, body] = mockedPost.mock.calls[0] as [string, Record<string, unknown>]
    expect(url).toBe('/api/settings/llm/models')
    expect(body.provider).toBe(catalog)
    const select = wrapper.find('select')
    expect(select.exists(), `VLM 页 ${provider} 拉取成功后应为下拉`).toBe(true)
    expect(select.findAll('option').map(o => o.text()).some(t => t.includes(`${provider}-model-a`))).toBe(true)
  })

  it('本地 llama 不给拉取按钮（模型是本地 gguf 文件名）', async () => {
    const wrapper = mount(AIConfigForm, {
      props: { config: makeConfig({ provider: 'llama' as AIConfig['provider'], model: 'qwen3.gguf' }), mode: 'vlm' },
    })
    await flushPromises()
    expect(wrapper.findAll('button').some(b => b.text().includes('获取模型列表'))).toBe(false)
    expect(wrapper.find('input[placeholder*="gguf"]').exists()).toBe(true)
  })
})

describe('AIConfigForm 保存时的上下文窗口', () => {
  beforeEach(() => {
    mockedPost.mockReset()
  })

  async function savePayload(cfg: AIConfig) {
    const wrapper = mount(AIConfigForm, { props: { config: cfg, mode: 'llm' } })
    await flushPromises()
    const btn = wrapper.findAll('button').find(b => b.text().includes('保存'))
    expect(btn).toBeTruthy()
    await btn!.trigger('click')
    return wrapper.emitted('save')![0][0] as Record<string, unknown>
  }

  it('库中原有窗口原值透传（不被表单覆盖）', async () => {
    const saved = await savePayload(makeConfig({ context_window: 131072 }))
    expect(saved.context_window).toBe(131072)
  })

  it('原配置无窗口时不写该字段（走后端默认，不落 null）', async () => {
    const cfg = makeConfig()
    delete (cfg as unknown as Record<string, unknown>).context_window
    const saved = await savePayload(cfg)
    expect('context_window' in saved).toBe(false)
  })
})
