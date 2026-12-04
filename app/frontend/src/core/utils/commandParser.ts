// frontend/src/core/utils/commandParser.ts
/**
 * 命令解析器
 *
 * 识别并解析用户输入的命令：
 * - [/work] - 通用创作入口
 * - [/change] <描述> - 快速修改
 * - [/refine] <描述> - 整体精修
 * - [/variant] [数量|维度] - 生成变体
 *
 * 兼容旧格式：/+work, /+change 等
 */

export type CommandType =
  | 'work'
  | 'change'
  | 'refine'
  | 'variant'
  | 'search'
  | 'none'

export interface ParsedCommand {
  type: CommandType
  args: string
  raw: string
}

/**
 * 解析用户输入的命令
 */
export function parseCommand(input: string): ParsedCommand {
  const trimmed = input.trim()

  // 检查是否以 [/command] 格式包裹
  const wrappedMatch = trimmed.match(/^\[\/(\w+)\](.*)$/)
  if (wrappedMatch) {
    const commandType = wrappedMatch[1]
    const args = wrappedMatch[2].trim()
    return {
      type: isValidCommand(commandType) ? (commandType as CommandType) : 'none',
      args,
      raw: trimmed
    }
  }

  // 兼容旧格式：检查是否以 /+ 开头
  if (!trimmed.startsWith('/+')) {
    return {
      type: 'none',
      args: trimmed,
      raw: trimmed
    }
  }

  // 移除 /+ 前缀
  const withoutPrefix = trimmed.slice(2).trim()

  // 提取命令类型和参数
  const spaceIndex = withoutPrefix.indexOf(' ')

  if (spaceIndex === -1) {
    // 没有参数的命令（如 /+work, /+ref）
    const commandType = withoutPrefix as CommandType
    return {
      type: isValidCommand(commandType) ? commandType : 'none',
      args: '',
      raw: trimmed
    }
  }

  // 有参数的命令
  const commandType = withoutPrefix.slice(0, spaceIndex)
  const args = withoutPrefix.slice(spaceIndex + 1).trim()

  return {
    type: isValidCommand(commandType) ? (commandType as CommandType) : 'none',
    args,
    raw: trimmed
  }
}

/**
 * 检查是否是有效的命令类型
 */
function isValidCommand(cmd: string): boolean {
  const validCommands = ['work', 'change', 'refine', 'variant', 'search']
  return validCommands.includes(cmd)
}

/**
 * 格式化命令为显示文本
 */
export function formatCommandDisplay(parsed: ParsedCommand): string {
  const commandLabels: Record<CommandType, string> = {
    work: '创作',
    change: '修改',
    refine: '精修',
    variant: '变体',
    search: '查询',
    none: ''
  }

  const label = commandLabels[parsed.type]
  if (!label) return parsed.raw

  return parsed.args ? `${label}: ${parsed.args}` : label
}

/**
 * 获取命令的图标
 */
export function getCommandIcon(type: CommandType): string {
  const icons: Record<CommandType, string> = {
    work: 'Palette',
    change: 'Pencil',
    refine: 'Sparkles',
    variant: 'RefreshCw',
    search: 'Search',
    none: 'MessageCircle'
  }
  return icons[type] || 'MessageCircle'
}
