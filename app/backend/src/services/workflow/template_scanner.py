# backend/app/services/workflow/template_scanner.py
import re
from src.utils.logger import global_logger

# 能带槽位后缀（_1/_2/...）的已知基名。只有匹配到这些基名的字段，才会把末尾数字视为 slot_index。
# 避免误伤 text_g / text_l 之类非槽位字段。
_SLOTTED_FIELD_BASES = {
    "switch", "lora_name", "model_weight", "clip_weight",
    "model_str", "clip_str", "strength_model", "strength_clip",
    "text", "prompt", "positive", "negative",
}
_SLOT_FIELD_PATTERN = re.compile(r"^([a-z][a-z_]*?)_(\d+)$")


def _parse_slot_index(field_name: str):
    """从字段名（如 lora_name_2）解析出 (base, slot_index)。不匹配则返回 (field_name, None)。"""
    m = _SLOT_FIELD_PATTERN.match(field_name)
    if not m:
        return field_name, None
    base, num = m.group(1), int(m.group(2))
    if base in _SLOTTED_FIELD_BASES:
        return base, num
    return field_name, None

class TemplateScanner:
    """
    【智能模板扫描器 - 极严苛安检版】
    """
    @classmethod
    def topological_sort(cls, workflow_json: dict) -> list:
        """
        对 ComfyUI 工作流进行拓扑排序，返回符合数据流向的节点ID列表

        算法：Kahn's Algorithm (BFS-based topological sort)
        - 构建邻接表和入度表
        - 从入度为0的节点开始，逐层剥离
        - 返回排序后的节点ID列表
        """
        if not workflow_json:
            return []

        # 构建邻接表 (adjacency list) 和入度表 (in-degree)
        adjacency = {}  # node_id -> [dependent_node_ids]
        in_degree = {}  # node_id -> count of incoming edges

        # 初始化所有节点
        for node_id in workflow_json.keys():
            adjacency[node_id] = []
            in_degree[node_id] = 0

        # 遍历所有节点，构建依赖关系
        for node_id, node in workflow_json.items():
            if not isinstance(node, dict):
                continue

            inputs = node.get("inputs", {})

            # 遍历所有输入，找出依赖的上游节点
            for input_key, input_value in inputs.items():
                # ComfyUI 的连线格式: [upstream_node_id, output_slot_index]
                if isinstance(input_value, list) and len(input_value) >= 2:
                    upstream_node_id = str(input_value[0])

                    # 如果上游节点存在，建立边关系
                    if upstream_node_id in workflow_json:
                        adjacency[upstream_node_id].append(node_id)
                        in_degree[node_id] += 1
                    else:
                        # 跳过无效引用
                        global_logger.debug(f"节点 {node_id} 引用了不存在的上游节点 {upstream_node_id}")

        # Kahn's Algorithm: 从入度为0的节点开始
        queue = [node_id for node_id, degree in in_degree.items() if degree == 0]
        sorted_nodes = []

        while queue:
            # 取出入度为0的节点
            current = queue.pop(0)
            sorted_nodes.append(current)

            # 遍历其所有下游节点，减少入度
            for neighbor in adjacency[current]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        # 如果排序后的节点数量不等于原始节点数，说明存在环
        if len(sorted_nodes) != len(workflow_json):
            global_logger.warning("⚠️ [TopologicalSort] 检测到工作流存在循环依赖，返回原始顺序")
            return list(workflow_json.keys())

        return sorted_nodes

    @classmethod
    def scan(cls, workflow_json: dict, cached_assets: dict = None, object_info: dict = None) -> dict:
        global_logger.info("🔍 [TemplateScanner] 开始解析参数与进行物理环境全域核对...")
        if cached_assets is None:
            cached_assets = {}

        result = {
            "suggested_params": [],
            "detected_nodes": {},
            "requires_image": False,
            "warnings": [],
            "missing_models": [],
            "missing_nodes": []
        }

        normalized_assets = {}
        for cat, items in cached_assets.items():
            if isinstance(items, list):
                normalized_assets[cat] = {str(item).replace('\\', '/').split('/')[-1] for item in items}
                normalized_assets[cat].update({str(item).replace('\\', '/') for item in items})

        def is_asset_missing(category, asset_name):
            if not asset_name or not isinstance(asset_name, str):
                return False

            # 🛡️ 缓存为空时降级为不判断（避免误报）
            if not normalized_assets:
                return False

            cat_assets = normalized_assets.get(category, set())
            if not cat_assets:
                cat_assets = normalized_assets.get(category + "s", set())
            if not cat_assets:
                cat_assets = normalized_assets.get(category.rstrip("s"), set())

            # 该类别整个未扫描，静默放行
            if not cat_assets:
                return False

            clean_name = asset_name.replace('\\', '/')
            base_name = clean_name.split('/')[-1]
            return clean_name not in cat_assets and base_name not in cat_assets

        required_classes = set()

        # 预处理：通过 positive/negative 入口递归溯源所有 CLIPTextEncode* 节点的极性
        # 支持任意采样器（KSampler/KSamplerAdvanced/SamplerCustom*/自定义节点）以及
        # 中间的 conditioning 节点（ConditioningCombine/ConditioningConcat/ControlNetApply 等）
        polarity_by_node: dict = {}

        def _trace_clip_polarity(entry_node_id: str, polarity: str, seen: set):
            """从一个 conditioning 入口节点 BFS 上溯，给所有最终产生它的 CLIPTextEncode* 节点打标签。
            极性感知：在中间节点上溯时，跳过与当前极性相反的输入，避免 positive 追踪到达 negative 的 CLIPTextEncode。
            """
            if entry_node_id in seen:
                return
            seen.add(entry_node_id)
            up = workflow_json.get(entry_node_id)
            if not isinstance(up, dict):
                return
            up_class = up.get("class_type", "")
            if "CLIPTextEncode" in up_class:
                polarity_by_node.setdefault(entry_node_id, polarity)
                return
            for _input_name, _v in up.get("inputs", {}).items():
                if not (isinstance(_v, list) and len(_v) >= 1):
                    continue
                _name_lower = _input_name.lower()
                if polarity == "positive" and any(kw in _name_lower for kw in ("negative", "neg_cond", "base_neg")):
                    continue
                if polarity == "negative" and any(kw in _name_lower for kw in ("positive", "pos_cond", "base_pos")):
                    continue
                _trace_clip_polarity(str(_v[0]), polarity, seen)

        for _nid, _node in workflow_json.items():
            if not isinstance(_node, dict):
                continue
            _inputs = _node.get("inputs", {})
            for _input_name, _input_val in _inputs.items():
                if not (isinstance(_input_val, list) and len(_input_val) >= 1):
                    continue
                _name_lower = _input_name.lower()
                if "negative" in _name_lower:
                    _trace_clip_polarity(str(_input_val[0]), "negative", set())
                elif any(kw in _name_lower for kw in ("positive", "pos_cond")):
                    _trace_clip_polarity(str(_input_val[0]), "positive", set())

        # 预处理：追踪 LoadImage 节点的下游用途，区分主底图 vs ControlNet 参考图
        image_node_role: dict = {}

        def _classify_load_images():
            downstream = {}
            for _nid, _nd in workflow_json.items():
                if not isinstance(_nd, dict):
                    continue
                for _inp_name, _inp_val in _nd.get("inputs", {}).items():
                    if isinstance(_inp_val, list) and len(_inp_val) >= 2:
                        _src = str(_inp_val[0])
                        if _src not in downstream:
                            downstream[_src] = []
                        downstream[_src].append((_nid, _inp_name))

            for _nid, _nd in workflow_json.items():
                if not isinstance(_nd, dict):
                    continue
                if _nd.get("class_type") not in ("LoadImage", "LoadImageMask"):
                    continue
                role = "reference"
                _queue = [_nid]
                _visited = set()
                while _queue:
                    _cur = _queue.pop(0)
                    if _cur in _visited:
                        continue
                    _visited.add(_cur)
                    found = False
                    for _tgt_id, _tgt_input in downstream.get(_cur, []):
                        _tgt_class = workflow_json.get(_tgt_id, {}).get("class_type", "")
                        # VAE 编码家族（含 VAEEncodeTiled/VAEEncodeSD3/FluxVAEEncode 等社区变体）
                        if "VAE" in _tgt_class and "Encode" in _tgt_class:
                            role = "primary_image"
                            found = True
                            break
                        # 参考图家族：ControlNet / IPAdapter / Redux / 其他按输入字段名判断
                        if (
                            "ControlNet" in _tgt_class
                            or "IPAdapter" in _tgt_class
                            or "Redux" in _tgt_class
                            or "controlnet" in _tgt_input.lower()
                            or "image_" in _tgt_input.lower()
                        ):
                            role = "controlnet_ref"
                            found = True
                            break
                        _queue.append(_tgt_id)
                    if found:
                        break
                image_node_role[_nid] = role

        _classify_load_images()

        try:
            for node_id, node in workflow_json.items():
                if not isinstance(node, dict) or "class_type" not in node: continue

                class_type = node["class_type"]
                required_classes.add(class_type)

                inputs = node.get("inputs", {})
                title = node.get("_meta", {}).get("title", class_type)

                # 如果是 CLIP 文本编码节点且命中了极性，把极性写进 title 以便分组/区分
                if "CLIPTextEncode" in class_type:
                    polarity = polarity_by_node.get(str(node_id))
                    if polarity == "positive" and "正向" not in title:
                        title = f"{title}（正向）"
                    elif polarity == "negative" and "反向" not in title:
                        title = f"{title}（反向）"

                # 如果是 LoadImage 节点，根据下游用途分配语义化 title
                if class_type in ("LoadImage", "LoadImageMask"):
                    _img_role = image_node_role.get(str(node_id), "reference")
                    if _img_role == "primary_image":
                        title = "📤 底图上传"
                    elif _img_role == "controlnet_ref":
                        title = f"🎯 ControlNet 参考图"
                    else:
                        title = f"🖼️ 参考图"

                scalar_inputs = {k: v for k, v in inputs.items() if not isinstance(v, list)}
                result["detected_nodes"][node_id] = {
                    "class_type": class_type,
                    "title": title,
                    "scalar_inputs": scalar_inputs
                }

                # 模型探测
                ckpt = inputs.get("ckpt_name")
                if ckpt and is_asset_missing("checkpoints", ckpt):
                    result["missing_models"].append({"type": "主模型", "name": ckpt, "node": title})

                lora = inputs.get("lora_name")
                if lora and is_asset_missing("loras", lora):
                    result["missing_models"].append({"type": "LoRA", "name": lora, "node": title})

                cnet = inputs.get("control_net_name")
                if cnet and is_asset_missing("controlnets", cnet):
                    result["missing_models"].append({"type": "ControlNet", "name": cnet, "node": title})

                vae = inputs.get("vae_name")
                if vae and is_asset_missing("vae", vae):
                    result["missing_models"].append({"type": "VAE", "name": vae, "node": title})

                if "Upscale" in class_type and inputs.get("model_name") and is_asset_missing("upscale_models", inputs.get("model_name")):
                    result["missing_models"].append({"type": "Upscale", "name": inputs.get("model_name"), "node": title})

                ip_model = inputs.get("ipadapter_file")
                if ip_model and is_asset_missing("ipadapter", ip_model):
                    result["missing_models"].append({"type": "IPAdapter", "name": ip_model, "node": title})

                clip = inputs.get("clip_name")
                if clip and is_asset_missing("clip", clip):
                    result["missing_models"].append({"type": "CLIP", "name": clip, "node": title})

                # 🔥 新增：使用 object_info 动态提取所有参数
                if object_info and class_type in object_info:
                    cls._extract_params_from_object_info(
                        result["suggested_params"],
                        node_id,
                        node,
                        object_info[class_type],
                        title
                    )
                else:
                    # 🔧 回退到硬编码规则（兼容没有 object_info 的情况）
                    if object_info is not None:
                        global_logger.warning(
                            f"⚠️ [TemplateScanner] 节点 {node_id} ({class_type}) 未在 object_info 中，走硬编码 fallback，可能漏抽非白名单字段"
                        )
                    cls._extract_params_legacy(result["suggested_params"], node_id, node, title)

            # 检测缺失节点
            if object_info is not None:
                existing_classes = set(object_info.keys())
                missing_classes = required_classes - existing_classes

                if missing_classes:
                    from src.services.cluster.env_alignment import EnvAlignmentService
                    for m_class in missing_classes:
                        hint = EnvAlignmentService.resolve_missing_node_hint(m_class)
                        result["missing_nodes"].append({"class_type": m_class, "hint": hint})

            seen = set()
            deduped = []
            for p in result["suggested_params"]:
                if p["key"] not in seen:
                    seen.add(p["key"])
                    deduped.append(p)
                else:
                    # 使用确定性后缀（node_id）而不是随机数，确保同一工作流多次扫描结果一致
                    inject_nodes = [str(t.get("node_id")) for t in p.get("inject", [])]
                    suffix = "_".join(inject_nodes) if inject_nodes else "dup"
                    p["key"] = f"{p['key']}_{suffix}"
                    seen.add(p["key"])
                    deduped.append(p)
            result["suggested_params"] = deduped

            # 添加拓扑排序后的节点顺序
            result["topological_order"] = cls.topological_sort(workflow_json)

            return result

        except Exception as e:
            global_logger.error(f"❌ [TemplateScanner] 扫描提取崩溃: {e}", exc_info=True)
            result["warnings"].append(f"扫描器参数提取中断: {str(e)}")
            return result

    @classmethod
    def _extract_params_from_object_info(cls, params_list: list, node_id: str, node: dict, node_schema: dict, title: str):
        """
        🔥 新增：使用 object_info 动态提取节点的所有参数

        object_info 格式示例：
        {
            "KSampler": {
                "input": {
                    "required": {
                        "seed": ["INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}],
                        "steps": ["INT", {"default": 20, "min": 1, "max": 10000}],
                        "cfg": ["FLOAT", {"default": 8.0, "min": 0.0, "max": 100.0}],
                        "sampler_name": [["euler", "euler_a", "heun", ...]],
                        ...
                    },
                    "optional": {...}
                }
            }
        }
        """
        class_type = node.get("class_type", "")
        inputs = node.get("inputs", {})

        # 获取节点的 Schema 定义
        input_schema = node_schema.get("input", {})
        required_inputs = input_schema.get("required", {})
        optional_inputs = input_schema.get("optional", {})

        # 合并 required 和 optional
        all_inputs = {**required_inputs, **optional_inputs}

        # 🔥 关键改动：遍历 Schema 中定义的所有字段，而不是只遍历 inputs 中已有的
        # 这样可以扫描到所有可配置参数，包括空字符串、默认值等
        field_index = 0
        for field_name, field_schema in all_inputs.items():
            # 获取当前值（如果存在）
            field_value = inputs.get(field_name)

            # 跳过连线类型的输入（格式为 [node_id, slot_index]）
            if isinstance(field_value, list):
                continue

            # 解析 Schema，提取类型和约束
            param_def = cls._parse_field_schema(field_name, field_value, field_schema, node_id, title, class_type, field_index)

            if param_def:
                params_list.append(param_def)
                field_index += 1

    @classmethod
    def _infer_semantic_role(cls, class_type: str, field_name: str, node_title: str) -> tuple:
        """
        根据 class_type 和 field_name 推断语义角色

        返回: (semantic_role: str, confidence: str)
        confidence: "high" | "medium" | "low"
        """
        node_title_lower = node_title.lower()

        # 提示词相关 (CLIPTextEncode 家族: 含 SDXL / SD3 等变体)
        # text_g / text_l 是 SDXL CLIPTextEncodeSDXL 的双 CLIP 文本字段
        if "CLIPTextEncode" in class_type and field_name in ("text", "text_g", "text_l"):
            # 高置信度：标题包含明确关键词
            if any(kw in node_title_lower for kw in ["positive", "正向", "正面"]):
                return ("positive_prompt_slot", "high")
            if any(kw in node_title_lower for kw in ["negative", "负向", "负面", "反向"]):
                return ("negative_prompt_slot", "high")

            # 中置信度：根据常见命名模式猜测
            if "prompt" in node_title_lower and "neg" not in node_title_lower:
                return ("positive_prompt_slot", "medium")

            # 低置信度：默认为 positive（大多数情况）
            return ("positive_prompt_slot", "low")

        # 采样器相关 (KSampler / KSamplerAdvanced / SamplerCustom* / 社区 *Sampler* 变体)
        if "KSampler" in class_type or "SamplerCustom" in class_type:
            role_map = {
                "cfg": ("cfg_slot", "high"),
                "steps": ("steps_slot", "high"),
                "sampler_name": ("sampler_slot", "high"),
                "scheduler": ("scheduler_slot", "high"),
                "seed": ("seed_slot", "high"),
                "noise_seed": ("seed_slot", "high"),
                "denoise": ("denoise_slot", "high")
            }
            if field_name in role_map:
                return role_map[field_name]

        # LoRA 加载器（含 LoraLoaderModelOnly / Power Lora Loader 等社区变体）
        if "LoraLoader" in class_type or ("Lora" in class_type and "Load" in class_type):
            if field_name == "lora_name":
                return ("lora_slot", "high")
            if field_name in ["strength_model", "strength_clip"]:
                return ("lora_strength_slot", "high")

        # 模型加载器（Checkpoint 家族 / UNETLoader 等）
        if ("Checkpoint" in class_type and "Load" in class_type) or class_type == "UNETLoader":
            if field_name in ("ckpt_name", "unet_name"):
                return ("checkpoint_slot", "high")

        # 图片输入
        if class_type in ["LoadImage", "LoadImageMask"]:
            if field_name == "image":
                return ("image_input_slot", "high")

        # 尺寸控制
        if field_name == "width":
            return ("width_slot", "high")
        if field_name == "height":
            return ("height_slot", "high")

        # VAE（Loader / Encode / Decode 家族）
        if "VAE" in class_type and ("Load" in class_type or "Encode" in class_type or "Decode" in class_type):
            if field_name == "vae_name":
                return ("vae_slot", "high")

        # ControlNet
        if "ControlNet" in class_type:
            if field_name == "control_net_name":
                return ("controlnet_slot", "high")
            if field_name == "strength":
                return ("controlnet_strength_slot", "high")

        # 未识别的参数
        return ("unknown", "low")

    @classmethod
    def _parse_field_schema(cls, field_name: str, current_value: any, field_schema: list, node_id: str, title: str, class_type: str, field_index: int = 0) -> dict:
        """
        解析 ComfyUI 的字段 Schema，生成 exposed_params 格式

        field_schema 格式：
        - ["INT", {"default": 20, "min": 1, "max": 100}]
        - ["FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.01}]
        - [["option1", "option2", "option3"]]  # combo
        - ["STRING", {"multiline": True}]

        新增参数：
        - field_index: 字段在节点内的顺序索引，用于生成 display_order
        """
        if not isinstance(field_schema, list) or len(field_schema) == 0:
            return None

        # 生成唯一 key
        key = f"{field_name}_{node_id}"

        # 生成友好的 label
        label = cls._generate_friendly_label(field_name, title, class_type)

        # 生成 group（使用节点标题作为分组名）
        group = title

        # 识别槽位索引（例如 lora_name_2 → slot_index=2；普通字段为 None）
        _, slot_index = _parse_slot_index(field_name)

        # 生成 display_order（节点ID * 1000 + 字段索引，确保同节点参数聚合且有序）
        try:
            display_order = int(node_id) * 1000 + field_index
        except (ValueError, TypeError):
            # 如果 node_id 不是数字，使用哈希值
            display_order = hash(node_id) % 100000 + field_index

        # 第一个元素是类型定义
        type_def = field_schema[0]

        # 第二个元素（如果存在）是约束条件
        constraints = field_schema[1] if len(field_schema) > 1 and isinstance(field_schema[1], dict) else {}

        # ★ image_upload 约束优先检查 (ComfyUI LoadImage 节点的 image 字段)
        # object_info 报告为 ["STRING", {"image_upload": true}]，无论 type_def 是什么，
        # 只要 constraints 包含 image_upload 就识别为图片上传类型
        if constraints.get("image_upload"):
            semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
            return {
                "key": key,
                "label": label,
                "type": "image_upload",
                "semantic_role": semantic_role,
                "confidence": confidence,
                "value_type": "image",
                "default": current_value,
                "group": group,
                "display_order": display_order,
                "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}],
                "slot_index": slot_index
            }

        # 根据类型生成参数定义
        if isinstance(type_def, list):
            # Combo 类型（下拉选择）
            semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)

            # 🔧 模型文件类 combo 字段（checkpoint/unet/lora/vae/controlnet）
            # 改为 asset_select，让前端动态获取可用模型列表而非依赖静态 combo 快照
            ASSET_CATEGORY_MAP = {
                "checkpoint_slot": "checkpoint",
                "lora_slot": "lora",
                "vae_slot": "vae",
                "controlnet_slot": "controlnet",
                "clip_slot": "clip",
            }
            asset_category = ASSET_CATEGORY_MAP.get(semantic_role)
            if asset_category:
                return {
                    "key": key,
                    "label": label,
                    "type": "asset_select",
                    "semantic_role": semantic_role,
                    "confidence": confidence,
                    "value_type": "string",
                    "default": current_value,
                    "asset_category": asset_category,
                    "options": type_def,  # 保留静态快照作为 fallback
                    "group": group,
                    "display_order": display_order,
                    "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
                }

            return {
                "key": key,
                "label": label,
                "type": "combo",
                "semantic_role": semantic_role,
                "confidence": confidence,
                "value_type": "string",
                "default": current_value,
                "options": type_def,
                "group": group,
                "display_order": display_order,
                "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
            }

        elif type_def == "INT":
            # 整数类型
            min_val = constraints.get("min", 0)
            max_val = constraints.get("max", 100)
            step = constraints.get("step", 1)

            # 特殊处理：seed 类型
            if field_name in ["seed", "noise_seed", "random_seed"]:
                semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
                return {
                    "key": key,
                    "label": label,
                    "type": "seed",
                    "semantic_role": semantic_role,
                    "confidence": confidence,
                    "value_type": "int",
                    "default": current_value,
                    "group": group,
                    "display_order": display_order,
                    "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
                }

            # 如果范围较大，使用 slider
            if max_val - min_val > 10:
                semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
                return {
                    "key": key,
                    "label": label,
                    "type": "slider",
                    "semantic_role": semantic_role,
                    "confidence": confidence,
                    "value_type": "int",
                    "min": min_val,
                    "max": max_val,
                    "step": step,
                    "default": current_value,
                    "group": group,
                    "display_order": display_order,
                    "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
                }
            else:
                semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
                return {
                    "key": key,
                    "label": label,
                    "type": "number",
                    "semantic_role": semantic_role,
                    "confidence": confidence,
                    "value_type": "int",
                    "default": current_value,
                    "group": group,
                    "display_order": display_order,
                    "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
                }

        elif type_def == "FLOAT":
            # 浮点数类型
            min_val = constraints.get("min", 0.0)
            max_val = constraints.get("max", 1.0)
            step = constraints.get("step", 0.01)

            semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
            return {
                "key": key,
                "label": label,
                "type": "slider",
                "semantic_role": semantic_role,
                "confidence": confidence,
                "value_type": "float",
                "min": min_val,
                "max": max_val,
                "step": step,
                "default": current_value,
                "group": group,
                "display_order": display_order,
                "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
            }

        elif type_def == "STRING":
            # ★ image_upload 约束: ComfyUI LoadImage 节点的 image 字段
            # object_info 报告为 ["STRING", {"image_upload": true}]，必须识别为图片上传类型
            # (顶层已做通用检查, 此处为 STRING 分支的兜底)
            if constraints.get("image_upload"):
                semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
                return {
                    "key": key,
                    "label": label,
                    "type": "image_upload",
                    "semantic_role": semantic_role,
                    "confidence": confidence,
                    "value_type": "image",
                    "default": current_value,
                    "group": group,
                    "display_order": display_order,
                    "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}],
                    "slot_index": slot_index
                }

            # 字符串类型
            multiline = constraints.get("multiline", False)

            semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)

            # 特殊处理：提示词字段 (含 SDXL 的 text_g / text_l)
            if field_name in ["text", "prompt", "positive", "negative", "text_g", "text_l"]:
                return {
                    "key": key,
                    "label": label,
                    "type": "text",
                    "format": "textarea" if multiline or field_name in ("text", "prompt", "text_g", "text_l") else "text",
                    "semantic_role": semantic_role,
                    "confidence": confidence,
                    "value_type": "string",
                    "default": current_value,
                    "group": group,
                    "display_order": display_order,
                    "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
                }

            return {
                "key": key,
                "label": label,
                "type": "text",
                "semantic_role": semantic_role,
                "confidence": confidence,
                "value_type": "string",
                "default": current_value,
                "group": group,
                "display_order": display_order,
                "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
            }

        elif type_def == "BOOLEAN":
            semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
            return {
                "key": key,
                "label": label,
                "type": "boolean",
                "semantic_role": semantic_role,
                "confidence": confidence,
                "value_type": "bool",
                "default": current_value,
                "group": group,
                "display_order": display_order,
                "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
            }

        elif type_def == "IMAGE":
            semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
            return {
                "key": key,
                "label": label,
                "type": "image_upload",
                "semantic_role": semantic_role,
                "confidence": confidence,
                "value_type": "string",
                "default": current_value,
                "group": group,
                "display_order": display_order,
                "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
            }

        else:
            # 未知类型，默认为文本
            semantic_role, confidence = cls._infer_semantic_role(class_type, field_name, title)
            return {
                "key": key,
                "label": label,
                "type": "text",
                "semantic_role": semantic_role,
                "confidence": confidence,
                "value_type": "string",
                "default": current_value,
                "group": group,
                "display_order": display_order,
                "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}], "slot_index": slot_index
            }

    @classmethod
    def _generate_friendly_label(cls, field_name: str, title: str, class_type: str) -> str:
        """生成友好的参数标签。带槽位后缀的字段（如 lora_name_2）会自动加上 #N。"""
        base_map = {
            "seed": "随机种子",
            "steps": "采样步数",
            "cfg": "引导强度",
            "sampler_name": "采样器",
            "scheduler": "调度器",
            "denoise": "重绘幅度",
            "text": "文本",
            "prompt": "提示词",
            "positive": "正向提示词",
            "negative": "负向提示词",
            "width": "宽度",
            "height": "高度",
            "batch_size": "批次大小",
            "ckpt_name": "模型",
            "lora_name": "LoRA",
            "strength_model": "模型强度",
            "strength_clip": "CLIP强度",
            "model_weight": "模型强度",
            "clip_weight": "CLIP强度",
            "model_str": "模型强度",
            "clip_str": "CLIP强度",
            "control_net_name": "ControlNet",
            "image": "图片",
            "vae_name": "VAE",
            "switch": "开关",
            "text_g": "文本 G",
            "text_l": "文本 L",
        }

        # CLIPTextEncode 文本字段：根据节点标题推断正负向
        if "CLIPTextEncode" in class_type and field_name == "text":
            title_lower = title.lower()
            if any(kw in title_lower for kw in ["neg", "反向", "排除", "负"]):
                return "反向提示词"
            if any(kw in title_lower for kw in ["pos", "正向", "正面"]):
                return "正向提示词"
            return "提示词"

        # 直接命中
        if field_name in base_map:
            return base_map[field_name]

        # 槽位字段（如 lora_name_2 → 基名 lora_name + slot 2）
        base, slot = _parse_slot_index(field_name)
        if slot is not None and base in base_map:
            return f"{base_map[base]} #{slot}"

        # 兜底：下划线转空格 + Title Case
        return field_name.replace("_", " ").title()

    @classmethod
    def _extract_params_legacy(cls, params_list: list, node_id: str, node: dict, title: str):
        """
        旧硬编码回退（待下线）：仅当 object_info 缺失时走此路径。
        新代码走 _extract_params_from_object_info。rescan-params 仍传 None，暂保留。
        """
        import warnings
        warnings.warn("TemplateScanner._extract_params_legacy deprecated", DeprecationWarning, stacklevel=2)
        class_type = node.get("class_type", "")
        inputs = node.get("inputs", {})

        # 原有的硬编码逻辑
        if "CLIPTextEncode" in class_type:
            # SDXL 节点 (CLIPTextEncodeSDXL) 有 text_g / text_l 两个独立 CLIP 字段
            text_fields = {}
            for f in ("text", "text_g", "text_l"):
                v = inputs.get(f)
                if v is not None:
                    text_fields[f] = v

            title_lower = title.lower()
            for field_name, text_value in text_fields.items():
                is_neg = any(kw in title_lower for kw in ["neg", "反向", "排除", "负"]) or \
                         any(kw in str(text_value)[:40].lower() for kw in ["bad", "worst", "lowres", "nsfw", "ugly", "error"])
                key = f"negative_{field_name}_{node_id}" if is_neg else f"{field_name}_{node_id}"
                semantic_role = "negative_prompt_slot" if is_neg else "positive_prompt_slot"
                params_list.append({
                    "key": key,
                    "label": f"反向提示词 ({title})" if is_neg else f"正向提示词 ({title})",
                    "type": "text",
                    "format": "textarea",
                    "default": text_value,
                    "value_type": "string",
                    "semantic_role": semantic_role,
                    "inject": [{"node_id": node_id, "field": field_name, "class_type": class_type}]
                })

        ckpt = inputs.get("ckpt_name")
        if ckpt:
            params_list.append({
                "key": f"checkpoint_{node_id}",
                "label": f"主模型 ({title})",
                "type": "asset_select",
                "asset_category": "checkpoint",
                "default": ckpt,
                "value_type": "string",
                "inject": [{"node_id": node_id, "field": "ckpt_name", "class_type": class_type}]
            })

        unet = inputs.get("unet_name")
        if unet:
            params_list.append({
                "key": f"unet_{node_id}",
                "label": f"UNET 模型 ({title})",
                "type": "asset_select",
                "asset_category": "checkpoint",
                "default": unet,
                "value_type": "string",
                "inject": [{"node_id": node_id, "field": "unet_name", "class_type": class_type}]
            })

        vae = inputs.get("vae_name")
        if vae:
            params_list.append({
                "key": f"vae_{node_id}",
                "label": f"VAE 模型 ({title})",
                "type": "asset_select",
                "asset_category": "vae",
                "default": vae,
                "value_type": "string",
                "inject": [{"node_id": node_id, "field": "vae_name", "class_type": class_type}]
            })

        lora = inputs.get("lora_name")
        if lora:
            params_list.append({
                "key": f"lora_{node_id}",
                "label": f"LoRA 模型 ({title})",
                "type": "asset_select",
                "default": lora,
                "value_type": "string",
                "inject": [{"node_id": node_id, "field": "lora_name", "class_type": class_type}]
            })
            if "strength_model" in inputs:
                params_list.append({
                    "key": f"lora_{node_id}_strength",
                    "label": f"LoRA 强度 ({title})",
                    "type": "slider",
                    "min": 0,
                    "max": 2.0,
                    "step": 0.05,
                    "default": inputs.get("strength_model", 0.8),
                    "value_type": "float",
                    "semantic_role": "lora_slot",
                    "inject": [{"node_id": node_id, "field": "strength_model", "class_type": class_type}, {"node_id": node_id, "field": "strength_clip", "class_type": class_type}]
                })

        if "KSampler" in class_type:
            cls._emit_sampler_params(params_list, node_id, inputs, title, class_type)

        if class_type == "EmptyLatentImage":
            params_list.extend([
                {
                    "key": f"width_{node_id}",
                    "label": f"图像宽度 ({title})",
                    "type": "number",
                    "default": inputs.get("width", 512),
                    "value_type": "int",
                    "inject": [{"node_id": node_id, "field": "width", "class_type": class_type}]
                },
                {
                    "key": f"height_{node_id}",
                    "label": f"图像高度 ({title})",
                    "type": "number",
                    "default": inputs.get("height", 512),
                    "value_type": "int",
                    "inject": [{"node_id": node_id, "field": "height", "class_type": class_type}]
                }
            ])

        if class_type == "LoadImage":
            params_list.append({
                "key": f"input_image_{node_id}",
                "label": f"上传底图 ({title})",
                "type": "image_upload",
                "value_type": "image",
                "inject": [{"node_id": node_id, "field": "image", "class_type": class_type}]
            })

    @classmethod
    def _emit_sampler_params(cls, params_list, node_id, inputs, title, class_type):
        specs = [
            ("steps", f"采样步数 ({title})", "slider", {"min": 1, "max": 100, "step": 1, "value_type": "int"}, "steps_slot"),
            ("cfg", f"引导强度 ({title})", "slider", {"min": 1.0, "max": 20.0, "step": 0.5, "value_type": "float"}, "cfg_slot"),
            ("seed", f"随机种子 ({title})", "seed", {"value_type": "int"}, "seed_slot"),
            ("sampler_name", f"采样器 ({title})", "combo", {"value_type": "string"}, "sampler_slot"),
            ("scheduler", f"调度算法 ({title})", "combo", {"value_type": "string"}, "scheduler_slot"),
        ]
        for field, label, ptype, extra, semantic_role in specs:
            if field in inputs:
                param = {
                    "key": f"{field}_{node_id}",
                    "label": label,
                    "type": ptype,
                    "default": inputs[field],
                    "inject": [{"node_id": node_id, "field": field, "class_type": class_type}],
                    "semantic_role": semantic_role,
                    **extra
                }
                params_list.append(param)
        if "denoise" in inputs:
            params_list.append({
                "key": f"denoise_{node_id}",
                "label": f"重绘幅度 ({title})",
                "type": "slider",
                "min": 0,
                "max": 1.0,
                "step": 0.05,
                "default": inputs["denoise"],
                "value_type": "float",
                "inject": [{"node_id": node_id, "field": "denoise", "class_type": class_type}]
            })