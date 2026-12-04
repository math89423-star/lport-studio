/**
 * 内置节点定义
 */

import type { NodeDefinition } from '../types'

export const BUILTIN_NODES: NodeDefinition[] = [
  // 1. 空文本输入节点
  {
    type: 'text_input',
    metadata: {
      name: 'text_input',
      displayName: '文本输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '输入文本数据',
      tags: ['输入', '文本'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        text: {
          type: 'string',
          portType: 'text',
          description: '输入文本内容',
          format: 'textarea',
          default: ''
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        text: { type: 'string', portType: 'text', description: '输出文本' }
      }
    }
  },

  // 2. 空图像输入节点
  {
    type: 'image_input',
    metadata: {
      name: 'image_input',
      displayName: '图像输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '输入图像数据',
      tags: ['输入', '图像'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        image_path: {
          type: 'string',
          portType: 'image_path',
          description: '图像文件或 URL',
          format: 'image_upload',
          default: ''
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        image_path: { type: 'string', portType: 'image_path', description: '图像路径' }
      }
    }
  },

  // 3. 文本输出节点
  {
    type: 'text_output',
    metadata: {
      name: 'text_output',
      displayName: '文本输出',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '显示文本输出',
      tags: ['输出', '文本'],
      category: 'builtin',
      role: 'output'
    },
    inputSchema: {
      type: 'object',
      properties: {
        text: { type: 'string', portType: 'text', description: '输入文本' }
      }
    },
    outputSchema: {
      type: 'object',
      properties: {
        text: { type: 'string', portType: 'text', description: '输出文本' }
      }
    }
  },

  // 4. 图像输出节点
  {
    type: 'image_output',
    metadata: {
      name: 'image_output',
      displayName: '图像输出',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '显示图像输出',
      tags: ['输出', '图像'],
      category: 'builtin',
      role: 'output'
    },
    inputSchema: {
      type: 'object',
      properties: {
        image_path: { type: 'string', portType: 'image_path', description: '图像路径' }
      }
    },
    outputSchema: {
      type: 'object',
      properties: {
        image_path: { type: 'string', portType: 'image_path', description: '图像路径' }
      }
    }
  },

  // 5. 数值输入节点
  {
    type: 'number_input',
    metadata: {
      name: 'number_input',
      displayName: '数值输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '输入数值数据',
      tags: ['输入', '数值'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        value: {
          type: 'number',
          portType: 'number',
          description: '数值',
          format: 'number',
          default: 0.0
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        value: { type: 'number', portType: 'number', description: '输出数值' }
      }
    }
  },

  // 6. 滑块输入节点
  {
    type: 'slider_input',
    metadata: {
      name: 'slider_input',
      displayName: '滑块输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '通过滑块输入数值（0-1）',
      tags: ['输入', '数值'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        value: {
          type: 'number',
          portType: 'number',
          description: '滑块值',
          format: 'slider',
          minimum: 0.0,
          maximum: 1.0,
          default: 0.5
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        value: { type: 'number', portType: 'number', description: '输出数值' }
      }
    }
  },

  // 7. 布尔输入节点
  {
    type: 'boolean_input',
    metadata: {
      name: 'boolean_input',
      displayName: '布尔输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '输入布尔值（开关）',
      tags: ['输入', '布尔'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        value: {
          type: 'boolean',
          portType: 'boolean',
          description: '布尔值',
          format: 'checkbox',
          default: false
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        value: { type: 'boolean', portType: 'boolean', description: '输出布尔值' }
      }
    }
  },

  // 8. 文件输入节点
  {
    type: 'file_input',
    metadata: {
      name: 'file_input',
      displayName: '文件输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '输入文件数据',
      tags: ['输入', '文件'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        file_path: {
          type: 'string',
          portType: 'file',
          description: '文件路径或 URL',
          format: 'file_upload',
          default: ''
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        file_path: { type: 'string', portType: 'file', description: '文件路径' }
      }
    }
  },

  // 9. JSON 输入节点
  {
    type: 'json_input',
    metadata: {
      name: 'json_input',
      displayName: 'JSON 输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '输入 JSON 数据',
      tags: ['输入', '数据'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        json_data: {
          type: 'string',
          portType: 'json',
          description: 'JSON 数据',
          format: 'textarea',
          default: '{}'
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        json_data: { type: 'object', portType: 'json', description: '输出 JSON 数据' }
      }
    }
  },

  // 10. JSON 输出节点
  {
    type: 'json_output',
    metadata: {
      name: 'json_output',
      displayName: 'JSON 输出',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '显示 JSON 数据',
      tags: ['输出', '数据'],
      category: 'builtin',
      role: 'output'
    },
    inputSchema: {
      type: 'object',
      properties: {
        json_data: { type: 'object', portType: 'json', description: '输入 JSON 数据' }
      }
    },
    outputSchema: {
      type: 'object',
      properties: {
        json_data: { type: 'object', portType: 'json', description: '输出 JSON 数据' }
      }
    }
  },

  // 11. Mask 输入节点
  {
    type: 'mask_input',
    metadata: {
      name: 'mask_input',
      displayName: 'Mask 输入',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '输入 Mask 数据（上传/手绘/AI 生成）',
      tags: ['输入', '遮罩'],
      category: 'builtin',
      role: 'input'
    },
    inputSchema: {
      type: 'object',
      properties: {
        mask: {
          type: 'string',
          portType: 'mask',
          description: 'Mask 图像数据',
          format: 'image_upload',
          default: ''
        },
        source_image: {
          type: 'string',
          portType: 'image_path',
          description: '参考原图（连接后可启用手绘/AI生成）',
          format: 'image_upload',
          default: ''
        }
      },
      required: []
    },
    outputSchema: {
      type: 'object',
      properties: {
        mask: { type: 'string', portType: 'mask', description: '输出 Mask 数据' }
      }
    }
  },

  // 12. Mask 输出节点
  {
    type: 'mask_output',
    metadata: {
      name: 'mask_output',
      displayName: 'Mask 输出',
      version: '1.0.0',
      author: 'L-Port Team',
      description: '显示 Mask 输出',
      tags: ['输出', '遮罩'],
      category: 'builtin',
      role: 'output'
    },
    inputSchema: {
      type: 'object',
      properties: {
        mask: { type: 'string', portType: 'mask', description: '输入 Mask 数据' }
      }
    },
    outputSchema: {
      type: 'object',
      properties: {
        mask: { type: 'string', portType: 'mask', description: '输出 Mask 数据' }
      }
    }
  }
]
