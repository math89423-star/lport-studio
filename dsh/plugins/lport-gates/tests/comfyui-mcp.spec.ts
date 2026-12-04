/**
 * G-ComfyUI MCP 接线 spike (2026-08-25 架构裁定: 方案2 — dsh li-client 挂
 * artokun/comfyui-mcp, compact 元工具模式)。
 *
 * 验证目标:
 *  1. mcp-client 能 spawn `npx comfyui-mcp` (stdio) 并完成 MCP 握手
 *  2. compact 模式下注册 3 个元工具 (list_tools/describe_tool/call_tool)
 *     —— 解决 38 工具爆面 vs Lite 轨 ≤10 铁律的矛盾
 *  3. ComfyUI 后端不可达时, list_tools 仍应优雅返回 (控制面独立于引擎存活)
 */
import { describe, expect, it } from 'vitest'
import { Context } from '@deepseek-ai/cordis'
import { createUserMessage } from '@deepseek-ai/dsh-llm'
import { SessionId } from '@deepseek-ai/dsh-session'
import type { Agent } from '@deepseek-ai/dsh-agent'
import AgentLoop from '@deepseek-ai/dsh-agent-loop'
import { defineContentToolFixture } from '@deepseek-ai/dsh-tools'
import { mountAgentLoopTestDependencies } from '@deepseek-ai/dsh-agent-loop-testkit'
import * as McpClient from '@deepseek-ai/dsh-mcp-client'
import { MockAdapter, textResponse, toolCallResponse } from '../../../core/agent-loop/tests/mock-adapter.ts'

const COMFYUI_URL = process.env.LPORT_COMFYUI_URL ?? 'http://127.0.0.1:8188'

async function harness(): Promise<{ ctx: Context; adapter: MockAdapter }> {
  const ctx = new Context()
  await mountAgentLoopTestDependencies(ctx)
  await ctx.plugin(AgentLoop, { agents: [] })
  await ctx.plugin(McpClient as never, {
    serverName: 'comfyui',
    transport: 'stdio',
    command: 'npx',
    args: ['-y', 'comfyui-mcp@latest', '--compact'],
    env: {
      COMFYUI_URL,
      COMFYUI_MCP_TOOL_MODE: 'compact',
    },
    // 引擎不可达不应拖死插件装载 (生产语义同此)
    failOnStartupError: false,
    reconnect: { enabled: false },
  } as never)
  const adapter = new MockAdapter([
    toolCallResponse('c1', 'mcp__comfyui__list_tools', {}),
    textResponse('done'),
  ])
  ctx.llm.registerAdapter(['mock'], adapter)
  ctx.tools.register(defineContentToolFixture({
    name: 'probe',
    description: 'probe tool to force a second step when needed',
    parameters: {},
    execute: async () => [{ type: 'text', text: 'ok' }],
  }))
  return { ctx, adapter }
}

function send(agent: Agent, text: string) {
  agent.followup(createUserMessage({ content: [{ type: 'text', text }], source: { kind: 'user' } }))
}

function waitForIdle(ctx: Context, agent: Agent): Promise<void> {
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error('timeout waiting idle')), 120_000)
    const dispose = ctx.on('agent/status', ({ agent: s, status }) => {
      if (s === agent && status === 'idle') {
        clearTimeout(t)
        dispose()
        resolve()
      }
    })
  })
}

describe('G-ComfyUI: li-client × comfyui-mcp 接线 (compact 模式)', () => {
  it('元工具进模型可见工具面, 38 直连工具不泄漏', async () => {
    const { ctx, adapter } = await harness()
    const agent = ctx.agentLoop.create(SessionId('g-mcp-surface'), { provider: 'mock', model: 'mock' })
    send(agent, 'probe surface')
    await waitForIdle(ctx, agent)

    const toolNames = (adapter.requests[0]?.tools ?? []).map(t => t.name)
    expect(toolNames).toContain('mcp__comfyui__list_tools')
    expect(toolNames).toContain('mcp__comfyui__describe_tool')
    expect(toolNames).toContain('mcp__comfyui__call_tool')
    expect(toolNames.some(n => n.includes('enqueue_workflow'))).toBe(false)
  }, 180_000)

  it('模型调用 list_tools 走通 MCP 往返 (ComfyUI 离线也应优雅返回)', async () => {
    const { ctx, adapter } = await harness()
    const agent = ctx.agentLoop.create(SessionId('g-mcp'), { provider: 'mock', model: 'mock' })

    agent.followup(createUserMessage({ content: [{ type: 'text', text: 'list comfy tools' }], source: { kind: 'user' } }))
    await waitForIdle(ctx, agent)

    const results = [...agent.session.events]
      .filter(e => e.type === 'tool/result')
      .map(e => e.data.message.content.map(b => (b.type === 'text' ? b.text : '')).join(''))
    expect(results.length).toBeGreaterThan(0)
    void adapter
  }, 180_000)
})
