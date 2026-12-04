# backend/app/services/workflow/workflow_analyzer.py
import json
import re
import logging
from src.models.task_log import TaskLog
from src.core.extensions import db
from src.utils.logger import get_task_logger, global_logger

logger = logging.getLogger(__name__)

# Model filename extensions recognised across ComfyUI ecosystems
_MODEL_EXTENSIONS = ('.safetensors', '.ckpt', '.pt', '.pth', '.bin', '.onnx', '.sft', '.gguf')

# Comprehensive field-name → asset-category mapping.
# Covers vanilla ComfyUI nodes, community node families (Efficiency, rgthree, WAS, CR, etc.),
# and common custom-node conventions.
_MODEL_FIELD_CATEGORY_MAP: dict[str, str] = {
    # Checkpoints / base models
    'ckpt_name': 'checkpoints',
    'checkpoint_name': 'checkpoints',
    'base_model': 'checkpoints',
    'model_name': 'checkpoints',          # ambiguous; overridden per-class below
    'unet_name': 'checkpoints',
    'diffusion_model': 'checkpoints',

    # LoRA
    'lora_name': 'loras',
    'lora_name_1': 'loras',
    'lora_name_2': 'loras',
    'lora_name_3': 'loras',
    'lora_name_4': 'loras',
    'lora_name_5': 'loras',
    'lora_1': 'loras',
    'lora_2': 'loras',
    'lora_3': 'loras',

    # VAE
    'vae_name': 'vae',

    # ControlNet
    'control_net_name': 'controlnets',
    'controlnet_name': 'controlnets',

    # CLIP
    'clip_name': 'clip',
    'clip_name1': 'clip',
    'clip_name2': 'clip',
    'clip_name_1': 'clip',
    'clip_name_2': 'clip',

    # IPAdapter
    'ipadapter_file': 'ipadapter',
    'ipadapter_model': 'ipadapter',

    # Upscale
    'upscale_model': 'upscale_models',

    # Embedding / textual inversion
    'embedding_name': 'embeddings',

    # Style / GLIGEN / Hypernetwork
    'style_model': 'style_models',
    'gligen_model': 'gligen',
    'hypernetwork_name': 'hypernetworks',
}

# Per-class-type overrides for ambiguous field names.
# (class_type_substring, field_name) → category
_CLASS_FIELD_OVERRIDES: dict[tuple[str, str], str] = {
    ('Upscale', 'model_name'): 'upscale_models',
}


def _resolve_asset_category(class_type: str, field_name: str) -> str | None:
    """Return the asset category for a (class_type, field_name) pair, or None."""
    override_key = None
    for (ct_sub, fn), cat in _CLASS_FIELD_OVERRIDES.items():
        if ct_sub in class_type and fn == field_name:
            return cat

    # Slot-suffixed field matching: lora_name_2 → lora_name
    m = re.match(r'^([a-z][a-z_]*?)_(\d+)$', field_name)
    if m:
        base = m.group(1)
        if base in _MODEL_FIELD_CATEGORY_MAP:
            return _MODEL_FIELD_CATEGORY_MAP[base]

    return _MODEL_FIELD_CATEGORY_MAP.get(field_name)


def _is_model_filename(value: str) -> bool:
    """Check whether a string value looks like a model filename."""
    if not isinstance(value, str) or not value.strip():
        return False
    return value.lower().endswith(_MODEL_EXTENSIONS)


def _classify_by_filename(value: str, class_type: str) -> str | None:
    """Heuristic category guess from filename extension + class_type context."""
    ct_lower = class_type.lower()
    if any(kw in ct_lower for kw in ('lora', 'lycoris')):
        return 'loras'
    if any(kw in ct_lower for kw in ('controlnet', 'control')):
        return 'controlnets'
    if 'vae' in ct_lower:
        return 'vae'
    if 'upscale' in ct_lower:
        return 'upscale_models'
    if 'clip' in ct_lower:
        return 'clip'
    if 'ipadapter' in ct_lower:
        return 'ipadapter'
    if 'unet' in ct_lower:
        return 'checkpoints'
    # Default: treat as checkpoint
    return 'checkpoints'


class WorkflowAnalyzer:
    """Extract required model assets from ComfyUI workflow JSON.

    Supports both:
    - ``dict``: frontend (``{"nodes": [...], "links": [...]}``) or API format
    - ``EnumerationResult``: from ``WorkflowNodeEnumerator.enumerate()`` (preferred)
    """

    @staticmethod
    def extract_required_assets(source) -> dict[str, set]:
        """Return a dict of category→set<filename> for all model assets referenced.

        Args:
            source: ``dict`` (workflow JSON) or ``EnumerationResult`` (preferred).
        """
        required_assets: dict[str, set] = {
            "checkpoints": set(), "loras": set(),
            "controlnets": set(), "upscale_models": set(),
            "vae": set(), "clip": set(), "ipadapter": set(),
            "custom_nodes": set(),
        }
        if not source:
            return required_assets

        # EnumerationResult path (preferred — deterministic, no loss)
        if hasattr(source, 'raw_nodes') and hasattr(source, 'links'):
            WorkflowAnalyzer._extract_frontend_nodes(
                source.raw_nodes, source.links, required_assets
            )
            return required_assets

        # dict path (backward compat)
        workflow_json = source
        is_frontend = ("nodes" in workflow_json and isinstance(workflow_json.get("nodes"), list))

        if is_frontend:
            WorkflowAnalyzer._extract_frontend(workflow_json, required_assets)
        else:
            WorkflowAnalyzer._extract_api(workflow_json, required_assets)

        return required_assets

    # ── frontend-format extraction ──────────────────────────────────────

    @staticmethod
    def _extract_frontend_nodes(nodes: list, links: list, assets: dict[str, set]) -> None:
        """Extract model assets from raw nodes + links (no dict wrapper needed).

        Preferred entry point when consuming WorkflowNodeEnumerator output.
        """
        if not isinstance(nodes, list):
            global_logger.warning("[WorkflowAnalyzer] _extract_frontend_nodes: nodes is not a list")
            return

        if not nodes:
            global_logger.warning("[WorkflowAnalyzer] _extract_frontend_nodes: nodes list is empty — 无法提取模型")
            return

        global_logger.info(f"[WorkflowAnalyzer] 开始提取: {len(nodes)} 个节点, {len(links) if isinstance(links, list) else 0} 条连线")

        # Build node-by-id lookup for link traversal
        node_by_id: dict = {}
        for n in nodes:
            nid = n.get("id")
            if nid is not None:
                node_by_id[nid] = n

        model_count = 0
        for node in nodes:
            if not isinstance(node, dict):
                continue
            class_type = node.get("type") or node.get("class_type") or ""
            assets["custom_nodes"].add(class_type)

            # ---- A. Scan widget_values for model filenames ----
            widgets = node.get("widgets_values", [])
            if isinstance(widgets, dict):
                widgets = list(widgets.values())
            elif not isinstance(widgets, list):
                widgets = []

            for val in widgets:
                if isinstance(val, str) and _is_model_filename(val):
                    cat = _classify_by_filename(val, class_type)
                    # Guard: also check input definitions to refine categorisation
                    inputs_defs = node.get("inputs") or []
                    for inp in (inputs_defs or []):
                        inp_name = inp.get("name", "") if isinstance(inp, dict) else ""
                        cat2 = _resolve_asset_category(class_type, inp_name)
                        if cat2:
                            cat = cat2
                            break
                    assets.setdefault(cat, set()).add(val)

            # ---- B. Scan node.inputs for connected model references ----
            inputs_list = node.get("inputs") or []
            if not isinstance(inputs_list, list):
                inputs_list = []
            # Also handle the case where "inputs" is a dict (some edge cases)
            if isinstance(node.get("inputs"), dict):
                # Already in dict form from an API node embedded in frontend
                for fname, fval in node["inputs"].items():
                    if isinstance(fval, str) and fval:
                        cat = _resolve_asset_category(class_type, fname)
                        if cat:
                            assets.setdefault(cat, set()).add(fval)

            # ---- C. Trace links to find upstream model-value provider nodes ----
            for inp_def in inputs_list:
                if not isinstance(inp_def, dict):
                    continue
                link_id = inp_def.get("link")
                inp_name = inp_def.get("name", "")
                cat = _resolve_asset_category(class_type, inp_name)
                if link_id is None or cat is None:
                    continue
                link_data = None
                if isinstance(links, list):
                    for lk in links:
                        if isinstance(lk, list) and len(lk) >= 4 and lk[0] == link_id:
                            link_data = lk
                            break
                if link_data is None:
                    continue
                src_node_id = link_data[1]
                src_node = node_by_id.get(src_node_id)
                if src_node is None:
                    continue
                src_widgets = src_node.get("widgets_values", [])
                if isinstance(src_widgets, dict):
                    src_widgets = list(src_widgets.values())
                elif not isinstance(src_widgets, list):
                    src_widgets = []
                for sw in src_widgets:
                    if isinstance(sw, str) and _is_model_filename(sw):
                        assets.setdefault(cat, set()).add(sw)
                        model_count += 1

        total = sum(len(v) for k, v in assets.items() if k != "custom_nodes")
        global_logger.info(f"[WorkflowAnalyzer] 提取完成: {total} 个模型, 分类: {[(k, list(v)) for k, v in assets.items() if v and k != 'custom_nodes']}")

    @staticmethod
    def _extract_frontend(workflow_json: dict, assets: dict[str, set]) -> None:
        """Backward-compat wrapper — delegates to _extract_frontend_nodes."""
        nodes = workflow_json.get("nodes", [])
        links = workflow_json.get("links", [])
        WorkflowAnalyzer._extract_frontend_nodes(nodes, links, assets)

    # ── API-format extraction ───────────────────────────────────────────

    @staticmethod
    def _extract_api(workflow_json: dict, assets: dict[str, set]) -> None:
        for node_id, node in workflow_json.items():
            if not isinstance(node, dict):
                continue
            class_type = node.get("class_type", "")
            if not class_type:
                continue
            assets["custom_nodes"].add(class_type)

            inputs = node.get("inputs", {})
            if not isinstance(inputs, dict):
                continue

            for field_name, field_value in inputs.items():
                # Skip linked inputs (list format: [node_id, slot])
                if isinstance(field_value, list):
                    continue
                if not isinstance(field_value, str) or not field_value.strip():
                    continue

                # Check known model field name → category mapping
                cat = _resolve_asset_category(class_type, field_name)
                if cat:
                    assets.setdefault(cat, set()).add(field_value)
                    continue

                # Generic fallback: does the value look like a model filename?
                if _is_model_filename(field_value):
                    cat = _classify_by_filename(field_value, class_type)
                    assets.setdefault(cat, set()).add(field_value)

    # ── tag / cluster (unchanged) ───────────────────────────────────────

    @staticmethod
    def async_tag_and_cluster(task_id, prompt, app):
        with app.app_context():
            from src.services.ai.llm_service import LLMService
            task = db.session.get(TaskLog, task_id)
            if not task:
                return

            task_log = get_task_logger(task_id=task_id)
            try:
                if not task.base_model and task.workflow_data:
                    try:
                        wf = json.loads(task.workflow_data) if isinstance(task.workflow_data, str) else task.workflow_data
                        assets = WorkflowAnalyzer.extract_required_assets(wf)
                        if assets["checkpoints"]:
                            task.base_model = list(assets["checkpoints"])[0]
                    except Exception as e:
                        task_log.debug(f"提取 base_model 失败: {e}")
                tags_result = LLMService.generate_image_tags(prompt, task.base_model or "Unknown")
                task.ai_tags = json.dumps(tags_result, ensure_ascii=False) if isinstance(tags_result, (dict, list)) else str(tags_result)
                db.session.commit()
                task_log.info(f"🧠 RAG 资产聚类成功, 提取向量标签: {tags_result}")
            except Exception as e:
                task_log.error(f"⚠️ RAG 聚类标签生成失败: {e}", exc_info=True)
                db.session.rollback()
