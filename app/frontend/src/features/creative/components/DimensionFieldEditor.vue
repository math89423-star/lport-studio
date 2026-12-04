<script setup lang="ts">
import { computed } from 'vue'
import type { DimensionField } from '@/core/api/copilot'

interface Props {
  dimensionKey: string
  dimensionData: DimensionField | null
}

interface Emits {
  (e: 'update', data: { field: string; value: any }): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const values = computed(() => props.dimensionData?.values || {})

function updateField(field: string, value: any) {
  emit('update', { field, value })
}
</script>

<template>
  <div class="dimension-field-editor">
    <!-- entity_count 维度 -->
    <div v-if="dimensionKey === 'entity_count'" class="field-group">
      <label>人物数量标签</label>
      <select :value="values.tag" @change="updateField('tag', ($event.target as HTMLSelectElement).value)">
        <option value="solo">solo</option>
        <option value="1girl">1girl</option>
        <option value="1boy">1boy</option>
        <option value="2girls">2girls</option>
        <option value="1girl_1boy">1girl_1boy</option>
        <option value="multiple_girls">multiple_girls</option>
      </select>
    </div>

    <!-- character 维度 -->
    <div v-else-if="dimensionKey === 'character'" class="field-group">
      <label>锚定模式</label>
      <select :value="values.anchor_mode" @change="updateField('anchor_mode', ($event.target as HTMLSelectElement).value)">
        <option value="lora_anchored">LoRA 锚定</option>
        <option value="model_native">模型原生</option>
        <option value="described">文本描述</option>
        <option value="reference_anchored">参考图锚定</option>
      </select>

      <label v-if="values.anchor_mode === 'lora_anchored'">角色名称</label>
      <input
        v-if="values.anchor_mode === 'lora_anchored'"
        :value="values.anchored_identity"
        @input="updateField('anchored_identity', ($event.target as HTMLInputElement).value)"
      />

      <label>主要表情</label>
      <input
        :value="values.expression_primary"
        @input="updateField('expression_primary', ($event.target as HTMLInputElement).value)"
      />
    </div>

    <!-- composition 维度 -->
    <div v-else-if="dimensionKey === 'composition'" class="field-group">
      <label>镜头类型</label>
      <select :value="values.shot_type" @change="updateField('shot_type', ($event.target as HTMLSelectElement).value)">
        <option value="full_body">全身</option>
        <option value="medium">中景</option>
        <option value="bust">半身</option>
        <option value="close_up">特写</option>
      </select>

      <label>相机角度</label>
      <select :value="values.camera_angle" @change="updateField('camera_angle', ($event.target as HTMLSelectElement).value)">
        <option value="eye_level">平视</option>
        <option value="low">仰视</option>
        <option value="high">俯视</option>
      </select>
    </div>

    <!-- pose 维度 -->
    <div v-else-if="dimensionKey === 'pose'" class="field-group">
      <label>静态姿势</label>
      <input
        :value="values.static_pose"
        @input="updateField('static_pose', ($event.target as HTMLInputElement).value)"
        placeholder="standing, sitting, lying..."
      />

      <label>手部策略</label>
      <input
        :value="values.hand_strategy"
        @input="updateField('hand_strategy', ($event.target as HTMLInputElement).value)"
        placeholder="arms_at_sides, hands_on_hips..."
      />
    </div>

    <!-- outfit 维度 -->
    <div v-else-if="dimensionKey === 'outfit'" class="field-group">
      <label>服装类型</label>
      <input
        :value="values.type"
        @input="updateField('type', ($event.target as HTMLInputElement).value)"
        placeholder="maid_outfit, school_uniform..."
      />

      <label>暴露程度</label>
      <select :value="values.exposure_level" @change="updateField('exposure_level', ($event.target as HTMLSelectElement).value)">
        <option value="modest">保守</option>
        <option value="standard">标准</option>
        <option value="revealing">暴露</option>
      </select>
    </div>

    <!-- scene 维度 -->
    <div v-else-if="dimensionKey === 'scene'" class="field-group">
      <label>背景</label>
      <input
        :value="values.background"
        @input="updateField('background', ($event.target as HTMLInputElement).value)"
        placeholder="classroom, outdoors, bedroom..."
      />

      <label>氛围</label>
      <input
        :value="values.atmosphere"
        @input="updateField('atmosphere', ($event.target as HTMLInputElement).value)"
        placeholder="peaceful, energetic..."
      />
    </div>

    <!-- lighting 维度 -->
    <div v-else-if="dimensionKey === 'lighting'" class="field-group">
      <label>时间</label>
      <select :value="values.time" @change="updateField('time', ($event.target as HTMLSelectElement).value)">
        <option value="morning">清晨</option>
        <option value="afternoon">午后</option>
        <option value="evening">黄昏</option>
        <option value="night">夜晚</option>
      </select>

      <label>光线方向</label>
      <input
        :value="values.direction"
        @input="updateField('direction', ($event.target as HTMLInputElement).value)"
        placeholder="from window, overhead..."
      />
    </div>

    <!-- style 维度 -->
    <div v-else-if="dimensionKey === 'style'" class="field-group">
      <label>媒介</label>
      <input
        :value="values.medium"
        @input="updateField('medium', ($event.target as HTMLInputElement).value)"
        placeholder="digital painting, watercolor..."
      />

      <label>艺术流派</label>
      <input
        :value="values.art_movement"
        @input="updateField('art_movement', ($event.target as HTMLInputElement).value)"
        placeholder="anime, realistic..."
      />
    </div>

    <!-- 🔧 P2-6 修复: custom 自定义维度 -->
    <div v-else-if="dimensionKey === 'custom'" class="field-group">
      <label>自定义标签</label>
      <input
        :value="values.tags"
        @input="updateField('tags', ($event.target as HTMLInputElement).value)"
        placeholder="输入自定义标签，用逗号分隔"
      />

      <label>自定义描述</label>
      <textarea
        :value="values.description"
        @input="updateField('description', ($event.target as HTMLTextAreaElement).value)"
        placeholder="输入自定义描述..."
        rows="3"
      />
    </div>

    <!-- 其他维度 -->
    <div v-else class="field-group">
      <p class="placeholder">该维度暂无编辑器，请使用 LLM 辅助修改</p>
    </div>
  </div>
</template>

<style scoped>
.dimension-field-editor {
  padding: 12px;
  background: rgba(255, 255, 255, 0.05);
  border-radius: 8px;
}

.field-group {
  margin-bottom: 12px;
}

.field-group:last-child {
  margin-bottom: 0;
}

label {
  display: block;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.7);
  margin-bottom: 4px;
  margin-top: 8px;
}

label:first-child {
  margin-top: 0;
}

input, select {
  width: 100%;
  padding: 6px 10px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 4px;
  color: white;
  font-size: 13px;
}

input:focus, select:focus {
  outline: none;
  border-color: rgba(102, 126, 234, 0.5);
  background: rgba(0, 0, 0, 0.4);
}

textarea {
  width: 100%;
  padding: 6px 10px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 4px;
  color: white;
  font-size: 13px;
  font-family: inherit;
  resize: vertical;
}

textarea:focus {
  outline: none;
  border-color: rgba(102, 126, 234, 0.5);
  background: rgba(0, 0, 0, 0.4);
}

.placeholder {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.5);
  text-align: center;
  padding: 20px;
}
</style>
