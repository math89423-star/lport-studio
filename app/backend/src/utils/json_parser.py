# # backend/app/utils/json_parser.py
# # 功能描述：
# # 用于解析和动态替换ComfyUI工作流JSON的工具类

# import json
# import os
# import random
# from src.core.config import Config

# # 定义预处理器的三档懒人模板
# PREPROCESS_PRESETS = {
#     "canny": {"soft": {"low_threshold": 50, "high_threshold": 100}, "balanced": {"low_threshold": 100, "high_threshold": 200}, "strict": {"low_threshold": 150, "high_threshold": 250}},
#     "openpose": {"body_only": {"detect_hand": "disable", "detect_face": "disable", "detect_body": "enable"}, "balanced": {"detect_hand": "disable", "detect_face": "enable", "detect_body": "enable"}, "full": {"detect_hand": "enable", "detect_face": "enable", "detect_body": "enable"}},
#     "depth": {"full_scene": {"bg_threshold": 0.0}, "balanced": {"bg_threshold": 0.1}, "foreground": {"bg_threshold": 0.4}},
#     "normal": {"full_scene": {"bg_threshold": 0.0}, "balanced": {"bg_threshold": 0.1}, "foreground": {"bg_threshold": 0.4}}
# }

# IMG2IMG_PRESETS = {
#     "subtle": { # 微调增强 (保留原图特征，补充极少量细节)
#         "denoise": 0.3,
#         "steps": 30,
#         "sampler_name": "dpmpp_2m_sde",
#         "scheduler": "karras",
#         "cfg": 6.0
#     },
#     "style_transfer": { # 画风转换 (中度重绘，适合配合 LoRA 把照片变成二次元)
#         "denoise": 0.65,
#         "steps": 25,
#         "sampler_name": "euler_ancestral",
#         "scheduler": "karras",
#         "cfg": 7.5
#     },
#     "remake": { # 深度重绘 (仅保留基础构图，AI 自由发挥)
#         "denoise": 0.85,
#         "steps": 25,
#         "sampler_name": "euler_ancestral",
#         "scheduler": "normal",
#         "cfg": 8.0
#     }
# }

# class WorkflowParser:
#     @staticmethod
#     def load_template(template_name):
#         file_path = os.path.join(Config.TEMPLATE_DIR, template_name)
#         try:
#             with open(file_path, 'r', encoding='utf-8') as f:
#                 return json.load(f)
#         except Exception as e:
#             raise FileNotFoundError(f"无法加载工作流模板: {file_path}. Error: {e}")

#     @staticmethod
#     def inject_base_params(workflow, params):
#         """智能扫描式基础参数注入 (支持 KSampler 高级参数、预设模板 与 主模型动态切换)"""
        
#         task_type = params.get("task_type", "txt2img")
#         preset_name = params.get("preset", None)
        
#         if task_type == "img2img" and preset_name and preset_name in IMG2IMG_PRESETS:
#             preset_values = IMG2IMG_PRESETS[preset_name]
#             for key, value in preset_values.items():
#                 if params.get(key) is None:
#                     params[key] = value

#         # 1. 基础参数提取
#         seed = params.get("seed", random.randint(100000000000000, 999999999999999))
#         prompt = params.get("prompt", "")
#         negative_prompt = params.get("negative_prompt", "")
#         base_image = params.get("base_image", None)
#         ckpt_name = params.get("ckpt_name", None) 
        
#         # 2. KSampler 高级参数提取
#         steps = params.get("steps", 25)                  
#         cfg = params.get("cfg", 7.0)                     
#         sampler_name = params.get("sampler_name", "euler_ancestral") 
#         scheduler = params.get("scheduler", "karras")    
#         denoise = params.get("denoise", 1.0)             

#         enable_latent_upscale = params.get("enable_latent_upscale", False)
#         upscale_factor = float(params.get("upscale_factor", 1.5))
        
#         upscale_node_id = None
#         source_latent_link = None
        
#         # 首先扫描一遍，寻找潜空间放大节点
#         for node_id, node_info in list(workflow.items()):
#             if node_info.get("class_type") == "LatentUpscaleBy":
#                 upscale_node_id = node_id
#                 if "samples" in node_info.get("inputs", {}):
#                     source_latent_link = node_info["inputs"]["samples"] # 记录它的上游 (通常是 VAE Encode)
                
#                 if enable_latent_upscale:
#                     # 🟢 如果开启了潜空间放大，正常注入倍率和算法
#                     node_info["inputs"]["scale_by"] = upscale_factor
#                     if params.get("upscale_method"):
#                         node_info["inputs"]["upscale_method"] = params.get("upscale_method")

#         # 🔴 如果【未开启】潜空间放大，执行“连线短接”并销毁节点
#         if not enable_latent_upscale and upscale_node_id and source_latent_link:
#             for node_id, node_info in workflow.items():
#                 if "inputs" in node_info:
#                     for k, v in node_info["inputs"].items():
#                         # 扫描所有下游节点，如果有谁连向了潜空间放大节点，直接把它连向上游 (跳过它)
#                         if isinstance(v, list) and len(v) == 2 and str(v[0]) == str(upscale_node_id):
#                             node_info["inputs"][k] = source_latent_link
#             # 从 JSON 图中彻底抹除该节点，防止 ComfyUI 报错或执行多余操作
#             del workflow[upscale_node_id]
        
#         clip_nodes = []
        
#         for node_id, node_info in workflow.items():
#             class_type = node_info.get("class_type")
            
#             if class_type == "CheckpointLoaderSimple" and ckpt_name:
#                 node_info["inputs"]["ckpt_name"] = ckpt_name
            
#             elif class_type == "KSampler":
#                 node_info["inputs"]["seed"] = seed
#                 if "steps" in node_info["inputs"]: node_info["inputs"]["steps"] = steps
#                 if "cfg" in node_info["inputs"]: node_info["inputs"]["cfg"] = cfg
#                 if "sampler_name" in node_info["inputs"]: node_info["inputs"]["sampler_name"] = sampler_name
#                 if "scheduler" in node_info["inputs"]: node_info["inputs"]["scheduler"] = scheduler
#                 if "denoise" in node_info["inputs"]: node_info["inputs"]["denoise"] = denoise
                    
#             elif class_type == "CLIPTextEncode":
#                 clip_nodes.append(node_id)
                
#             elif class_type == "EmptyLatentImage":
#                 if params.get("width"): node_info["inputs"]["width"] = params.get("width")
#                 if params.get("height"): node_info["inputs"]["height"] = params.get("height")
                
#             elif class_type == "LoadImage" and base_image:
#                 node_info["inputs"]["image"] = base_image

#         if len(clip_nodes) >= 2:
#             clip_nodes.sort() 
#             workflow[clip_nodes[0]]["inputs"]["text"] = prompt
#             workflow[clip_nodes[1]]["inputs"]["text"] = negative_prompt
#         elif len(clip_nodes) == 1:
#             workflow[clip_nodes[0]]["inputs"]["text"] = prompt

#         return workflow
 
#     @staticmethod
#     def inject_dynamic_vae(workflow, vae_name=None):
#         """拦截并强行接管 VAE 数据流"""
#         if not vae_name or str(vae_name).lower() in ["none", "default", "baked"]:
#             return workflow

#         vae_loader_id = "199" 
#         workflow[vae_loader_id] = {
#             "class_type": "VAELoader",
#             "inputs": {"vae_name": vae_name}
#         }

#         vae_dependent_classes = ["VAEDecode", "VAEEncode", "VAEEncodeForInpaint", "UltimateSDUpscale"]
#         for node_id, node_info in workflow.items():
#             if node_info.get("class_type") in vae_dependent_classes:
#                 if "inputs" in node_info and "vae" in node_info["inputs"]:
#                     node_info["inputs"]["vae"] = [vae_loader_id, 0]

#         return workflow
    
#     @staticmethod
#     def inject_dynamic_loras(workflow, loras_list):
#         """动态串联无限多个 LoRA 节点"""
#         if not loras_list:
#             return workflow
            
#         # 自动寻找 Checkpoint 节点作为起点
#         checkpoint_node_id = None
#         for node_id, node_info in workflow.items():
#             if node_info.get("class_type") == "CheckpointLoaderSimple":
#                 checkpoint_node_id = node_id
#                 break
                
#         if not checkpoint_node_id: return workflow
        
#         current_model = [checkpoint_node_id, 0]
#         current_clip = [checkpoint_node_id, 1]
#         start_id = 200
        
#         for lora in loras_list:
#             node_lora_loader = str(start_id)
#             workflow[node_lora_loader] = {
#                 "class_type": "LoraLoader",
#                 "inputs": {
#                     "lora_name": lora.get("name"),
#                     "strength_model": lora.get("strength_model", 1.0),
#                     "strength_clip": lora.get("strength_clip", 1.0),
#                     "model": current_model,
#                     "clip": current_clip
#                 }
#             }
#             current_model = [node_lora_loader, 0]
#             current_clip = [node_lora_loader, 1]
#             start_id += 1
            
#         # 全图扫描：将需要 model 和 clip 的下游节点替换为最后一节 LoRA 的输出
#         for node_id, node_info in workflow.items():
#             class_type = node_info.get("class_type")
#             if class_type == "KSampler":
#                 node_info["inputs"]["model"] = current_model
#             elif class_type == "CLIPTextEncode":
#                 node_info["inputs"]["clip"] = current_clip
                
#         return workflow
    
#     @staticmethod
#     def inject_create_img_params(workflow, prompt, negative_prompt, seed=None):
#         if seed is None:
#             seed = random.randint(100000000000000, 999999999999999)
#         try:
#             if "6" in workflow: workflow["6"]["inputs"]["text"] = prompt
#             if "7" in workflow: workflow["7"]["inputs"]["text"] = negative_prompt
#             if "3" in workflow: workflow["3"]["inputs"]["seed"] = seed
#             return workflow
#         except KeyError as e:
#             raise ValueError(f"CreateImg 模板节点解析错误: {e}")

#     @staticmethod
#     def inject_preprocess_params(workflow, params):
#         """
#         专门为 PREPROCESS (预处理) 模式提供的方法。
#         自动扫描 params 中的多选预处理器，并注入真实的文件名。
#         """
#         if params is None:
#             params = {}
            
#         try:
#             # 💡 1. 基础注入：加载图像 (修复 ComfyUI 400 报错的核心)
#             image_filename = params.get("image_filename")
#             if "2" in workflow and image_filename:
#                 workflow["2"]["inputs"]["image"] = image_filename

#             # 💡 2. 节点映射 (请确认这些 ID 和你的 ContorlNet-Process.json 完全一致)
#             node_map = {
#                 "depth": "13",
#                 "normal": "15",
#                 "openpose": "31",
#                 "canny": "36",
#                 "lineart": "38" # 示例：如果你前端有 lineart，需在此补上真实节点ID
#             }

#             # 💡 3. 遍历前端发来的所有参数字典，寻找与预处理器匹配的 Key
#             for key, value in params.items():
#                 p_type = key.lower()
                
#                 # 检查当前 Key 是否为我们支持的预处理器类型，并且模板中确实有这个节点
#                 if p_type in node_map and str(node_map[p_type]) in workflow:
#                     node_id = str(node_map[p_type])
#                     inputs = workflow[node_id]["inputs"]

#                     # 确保传过来的是字典对象 (例如 {"preset": "balanced"})
#                     if isinstance(value, dict):
#                         # 检查是否使用了模板 (preset)
#                         preset_name = value.get("preset", "balanced")
#                         if preset_name in PREPROCESS_PRESETS.get(p_type, {}):
#                             preset_values = PREPROCESS_PRESETS[p_type][preset_name]
#                             inputs.update(preset_values)

#                         # 自定义参数覆盖 (优先级最高)
#                         for k, v in value.items():
#                             if k != "preset" and k in inputs:
#                                 inputs[k] = v

#             return workflow
#         except KeyError as e:
#             raise ValueError(f"预处理模板节点解析错误: {e}")
        
#     @staticmethod
#     def inject_controlnet_params(workflow, image_filename, process_params=None):
#         """
#         注入参考图，并根据 process_params 动态修改预处理器参数。
#         process_params 格式例如: 
#         {"canny": {"preset": "strict"}, "openpose": {"detect_hand": "enable"}}
#         """
#         if process_params is None:
#             process_params = {}
            
#         try:
#             # 基础注入：加载图像
#             if "2" in workflow:
#                 workflow["2"]["inputs"]["image"] = image_filename

#             # 节点映射
#             node_map = {
#                 "depth": "13",
#                 "normal": "15",
#                 "openpose": "31",
#                 "canny": "36"
#             }

#             # 遍历请求中指定的参数
#             for p_type, params in process_params.items():
#                 p_type = p_type.lower()
#                 if p_type not in node_map or str(node_map[p_type]) not in workflow:
#                     continue
                    
#                 node_id = str(node_map[p_type])
#                 inputs = workflow[node_id]["inputs"]

#                 # 1. 检查是否使用了模板 (preset)
#                 preset_name = params.get("preset", "balanced")
#                 if preset_name in PREPROCESS_PRESETS.get(p_type, {}):
#                     # 将模板参数应用到 inputs 中
#                     preset_values = PREPROCESS_PRESETS[p_type][preset_name]
#                     inputs.update(preset_values)

#                 # 2. 检查是否有用户自定义的参数覆盖 (自定义优先级最高)
#                 for key, value in params.items():
#                     if key != "preset" and key in inputs:
#                         inputs[key] = value

#             return workflow
#         except KeyError as e:
#             raise ValueError(f"ControlNet 模板节点解析错误: {e}")
        
#     @staticmethod
#     def inject_upscale_params(workflow, params):
#         image_filename = params.get("image_filename")
#         upscale_factor = float(params.get("upscale_factor", 2.0))
#         upscale_model = params.get("upscale_model") 
        
#         # 动态智能扫描，彻底告别写死的 ID
#         for node_id, node_info in workflow.items():
#             class_type = node_info.get("class_type")
            
#             # 1. 注入底图：找到真正的加载图像节点
#             if class_type == "LoadImage":
#                 if image_filename and "inputs" in node_info:
#                     node_info["inputs"]["image"] = image_filename
            
#             # 2. 💡 注入缩放倍率与插值算法 (核心修复)
#             elif class_type == "ImageScaleBy":
#                 if "inputs" in node_info:
#                     # 智能计算最终倍率，防止算力核弹爆炸
#                     calc_scale = upscale_factor
                    
#                     if upscale_model:
#                         model_name_lower = str(upscale_model).lower()
#                         # 嗅探模型自带的物理放大倍数
#                         if "4x" in model_name_lower:
#                             calc_scale = upscale_factor / 4.0
#                         elif "2x" in model_name_lower:
#                             calc_scale = upscale_factor / 2.0
#                         elif "8x" in model_name_lower:
#                             calc_scale = upscale_factor / 8.0
#                         else:
#                             # 默认兜底：绝大多数未标明倍数的模型都是 4x
#                             calc_scale = upscale_factor / 4.0
                            
#                     node_info["inputs"]["scale_by"] = calc_scale
                    
#                     # 动态注入前端传来的插值算法 (如果前端没传，就保留 JSON 里默认的 nearest-exact)
#                     if params.get("upscale_method"):
#                         node_info["inputs"]["upscale_method"] = params.get("upscale_method")
                    
#             # 3. 找到放大模型加载器，强行注入用户选择的模型
#             elif class_type == "UpscaleModelLoader":
#                 if upscale_model and "inputs" in node_info:
#                     node_info["inputs"]["model_name"] = upscale_model
                    
#         return workflow
    
#     @staticmethod
#     def inject_dynamic_controlnets(workflow, controlnets_list):
#         """
#         动态串联 ControlNet 节点 (终极智能扫描版，彻底告别硬编码 ID)
#         """
#         if not controlnets_list:
#             return workflow

#         # 1. 全图智能扫描：找到真正的 KSampler 节点
#         ksampler_id = None
#         for node_id, node_info in workflow.items():
#             class_type = node_info.get("class_type")
#             # 兼容普通采样器和终极分块放大采样器
#             if class_type in ["KSampler", "UltimateSDUpscale"]:
#                 ksampler_id = node_id
#                 break

#         if not ksampler_id:
#             print("[Warning] 未找到 KSampler，无法注入 ControlNet")
#             return workflow

#         # 2. 动态提取该采样器当前的 正向/反向 提示词输入来源
#         ksampler_inputs = workflow[ksampler_id]["inputs"]
#         current_positive = ksampler_inputs.get("positive")
#         current_negative = ksampler_inputs.get("negative")

#         if not current_positive or not current_negative:
#             return workflow

#         # 3. 在最外层加载一次 Union 模型
#         union_model_name = "diffusion_pytorch_model_promax.safetensors"
#         workflow["99"] = {
#             "class_type": "ControlNetLoader",
#             "inputs": {"control_net_name": union_model_name}
#         }

#         start_id = 100
#         union_type_map = {
#             "canny": "canny",
#             "depth": "depth",
#             "normal": "normal",
#             "openpose": "pose" 
#         }

#         # 4. 循环拼装控制链
#         for cn in controlnets_list:
#             cn_type = cn.get('type')
#             img_filename = cn.get('image_url').split('/')[-1]
#             strength = cn.get('strength', 1.0)

#             if cn_type not in union_type_map:
#                 continue

#             node_load_img = str(start_id)
#             node_set_union_type = str(start_id + 1)
#             node_cn_apply = str(start_id + 2)

#             workflow[node_load_img] = {
#                 "class_type": "LoadImage",
#                 "inputs": {"image": img_filename}
#             }

#             workflow[node_set_union_type] = {
#                 "class_type": "SetUnionControlNetType",
#                 "inputs": {
#                     "control_net": ["99", 0],
#                     "type": union_type_map[cn_type]
#                 }
#             }

#             workflow[node_cn_apply] = {
#                 "class_type": "ControlNetApplyAdvanced",
#                 "inputs": {
#                     "positive": current_positive,
#                     "negative": current_negative,
#                     "control_net": [node_set_union_type, 0],
#                     "image": [node_load_img, 0],
#                     "strength": strength,
#                     "start_percent": 0.0,
#                     "end_percent": 1.0
#                 }
#             }

#             # 流水线向后推进
#             current_positive = [node_cn_apply, 0]
#             current_negative = [node_cn_apply, 1]

#             start_id += 3

#         # 5. [最关键的一步] 把拼装好的控制链，重新插回真正的 KSampler！
#         workflow[ksampler_id]["inputs"]["positive"] = current_positive
#         workflow[ksampler_id]["inputs"]["negative"] = current_negative

#         return workflow


# backend/app/utils/json_parser.py
class WorkflowParser:
    @staticmethod
    def load_template(template_name):
        import json
        import os
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        template_path = os.path.join(base_dir, 'workflows_template', template_name)
        with open(template_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    @staticmethod
    def inject_txt2img_params(workflow, params):
        """💡 智能节点探测：告别硬编码 ID"""
        pos_assigned = False
        
        for node_id, node in workflow.items():
            class_type = node.get("class_type", "")
            inputs = node.get("inputs", {})
            
            # 1. 智能识别所有变种采样器
            if "KSampler" in class_type:
                if "seed" in inputs: inputs["seed"] = params.get("seed", inputs["seed"])
                if "steps" in inputs: inputs["steps"] = params.get("steps", inputs["steps"])
                if "cfg" in inputs: inputs["cfg"] = params.get("cfg_scale", inputs["cfg"])
                if "sampler_name" in inputs: inputs["sampler_name"] = params.get("sampler_name", inputs["sampler_name"])
                if "scheduler" in inputs: inputs["scheduler"] = params.get("scheduler", inputs["scheduler"])
                
            # 2. 智能识别大模型加载器
            elif class_type in ["CheckpointLoaderSimple", "CheckpointLoader"]:
                if "ckpt_name" in inputs: inputs["ckpt_name"] = params.get("model_name", inputs["ckpt_name"])
                
            # 3. 智能识别画布大小
            elif class_type == "EmptyLatentImage":
                if "width" in inputs: inputs["width"] = params.get("width", inputs["width"])
                if "height" in inputs: inputs["height"] = params.get("height", inputs["height"])
                
            # 4. 智能区分正负提示词 (通过标题识别，无标题则按顺序分配)
            elif class_type == "CLIPTextEncode":
                title = node.get("_meta", {}).get("title", "").lower()
                if "negative" in title:
                    inputs["text"] = params.get("negative_prompt", inputs.get("text", ""))
                elif "positive" in title or "prompt" in title:
                    inputs["text"] = params.get("prompt", inputs.get("text", ""))
                else:
                    # 兜底逻辑：如果没写标题，第一个遇到的算正向，第二个算负向
                    if pos_assigned:
                        inputs["text"] = params.get("negative_prompt", inputs.get("text", ""))
                    else:
                        inputs["text"] = params.get("prompt", inputs.get("text", ""))
                        pos_assigned = True
                        
        return workflow

    @staticmethod
    def inject_img2img_params(workflow, params):
        # 复用核心逻辑
        return WorkflowParser.inject_txt2img_params(workflow, params)

    @staticmethod
    def inject_upscale_params(workflow, params):
        for node_id, node in workflow.items():
            class_type = node.get("class_type", "")
            inputs = node.get("inputs", {})
            if class_type == "LoadImage" and "image_filename" in params:
                inputs["image"] = params["image_filename"]
            elif class_type == "UpscaleModelLoader":
                if "model_name" in inputs: inputs["model_name"] = params.get("upscale_model", inputs["model_name"])
        return workflow

    @staticmethod
    def inject_preprocess_params(workflow, params):
        for node_id, node in workflow.items():
            if node.get("class_type") == "LoadImage" and "image_filename" in params:
                node["inputs"]["image"] = params["image_filename"]
        return workflow