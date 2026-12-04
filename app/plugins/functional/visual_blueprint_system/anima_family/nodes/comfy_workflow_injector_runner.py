"""
ComfyWorkflowInjectorRunner — real ComfyUI workflow injection and execution.

Takes an AnimaRenderPackage, injects prompt strings into the Anima ComfyUI workflow
template, sends it to a real ComfyUI instance, and captures the results.

Blueprint ref: ANIMA_LOCAL_AGENT_EXECUTION_BLUEPRINT_V0_1 §6.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ..schemas.anima_schemas import (
    AnimaRenderPackage,
    AnimaRunManifest,
    ComfyLogs,
    GenerationSettings,
    ModelFiles,
    OutputImage,
    RunFailure,
)

_logger = logging.getLogger(__name__)

# ── Default workflow binding ────────────────────────────────────────────

DEFAULT_WORKFLOW_MANIFEST = {
    "template_id": "anima_standard_t2i_v0",
    "positive_prompt_node_id": "7",
    "negative_prompt_node_id": "5",
    "model_loader_node_id": "8",
    "clip_loader_node_id": "1",
    "vae_loader_node_id": "2",
    "sampler_node_id": "6",
    "latent_node_id": "4",
    "vae_decode_node_id": "3",
    "save_image_node_id": "9",
}


# ── Public API ──────────────────────────────────────────────────────────

async def run_workflow(
    render_package: AnimaRenderPackage,
    workflow_template_path: str,
    comfyui_api_url: str,
    case_id: str = "",
    run_dir: Optional[str] = None,
    timeout_seconds: int = 600,
    config: Optional[Dict[str, Any]] = None,
) -> AnimaRunManifest:
    """
    Inject prompts into Anima workflow template and execute on ComfyUI.

    Args:
        render_package: The AnimaRenderPackage from Node 2.
        workflow_template_path: Path to the Anima ComfyUI workflow JSON file.
        comfyui_api_url: ComfyUI server URL (e.g., http://127.0.0.1:8188).
        case_id: Case identifier.
        run_dir: Directory to save outputs (created if None).
        timeout_seconds: Maximum wait time for completion.
        config: Optional execution config overrides.

    Returns:
        AnimaRunManifest with full execution record.
    """
    cfg = _resolve_config(config)

    # ── Step 1: Load workflow template ──────────────────────────────
    try:
        with open(workflow_template_path, "r", encoding="utf-8") as f:
            workflow = json.load(f)
    except Exception as e:
        return _build_failure_manifest(
            case_id, render_package, "workflow_load",
            f"Failed to load workflow template: {e}",
        )

    # Compute template hash
    template_bytes = json.dumps(workflow, sort_keys=True).encode()
    template_hash = hashlib.sha256(template_bytes).hexdigest()[:16]

    # ── Step 2: Inject prompts ─────────────────────────────────────
    pos_node_id = render_package.workflow_binding.positive_prompt_node_id or "7"
    neg_node_id = render_package.workflow_binding.negative_prompt_node_id or "5"

    try:
        workflow = _inject_prompts(
            workflow, pos_node_id, neg_node_id,
            render_package.positive_prompt,
            render_package.negative_prompt,
        )
    except Exception as e:
        return _build_failure_manifest(
            case_id, render_package, "prompt_injection",
            f"Failed to inject prompts: {e}",
        )

    # ── Step 3: Inject generation settings ─────────────────────────
    sampler_node_id = cfg.get("sampler_node_id", "6")
    latent_node_id = cfg.get("latent_node_id", "4")
    try:
        workflow = _inject_settings(
            workflow, sampler_node_id, latent_node_id,
            render_package.generation_settings,
        )
    except Exception as e:
        _logger.warning("Failed to inject generation settings: %s", e)

    # ── Step 4: Set up run directory ───────────────────────────────
    if run_dir is None:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        run_dir = f"runs/anima/{timestamp}_{case_id or 'unknown'}/comfy_runs"

    os.makedirs(run_dir, exist_ok=True)

    # Save injected workflow
    workflow_json_path = os.path.join(run_dir, f"{case_id}_workflow.json")
    with open(workflow_json_path, "w", encoding="utf-8") as f:
        json.dump(workflow, f, ensure_ascii=False, indent=2)

    # ── Step 4.5: Convert workspace format to API format if needed ─────
    if "nodes" in workflow and isinstance(workflow.get("nodes"), list):
        workflow = _convert_workspace_to_api(workflow)
        api_wf_path = os.path.join(run_dir, f"{case_id}_workflow_api.json")
        with open(api_wf_path, "w", encoding="utf-8") as f:
            json.dump(workflow, f, ensure_ascii=False, indent=2)

    # ── Step 5: Send to ComfyUI ────────────────────────────────────
    comfy_url = comfyui_api_url.rstrip("/")

    try:
        prompt_id = await _queue_prompt(comfy_url, workflow, timeout_seconds)
    except Exception as e:
        return _build_failure_manifest(
            case_id, render_package, "queue_prompt",
            f"Failed to queue prompt: {e}",
        )

    comfy_run_id = prompt_id

    # ── Step 6: Poll for completion ────────────────────────────────
    try:
        images_data = await _poll_for_result(comfy_url, prompt_id, timeout_seconds)
    except Exception as e:
        return _build_failure_manifest(
            case_id, render_package, "sampling" if "timeout" not in str(e).lower() else "timeout",
            f"Failed to get result: {e}",
        )

    # ── Step 7: Save images ────────────────────────────────────────
    output_images: List[OutputImage] = []
    for i, img_data in enumerate(images_data):
        img_path = os.path.join(run_dir, f"{case_id}_{i:03d}.png")
        with open(img_path, "wb") as f:
            f.write(img_data)
        img_hash = hashlib.sha256(img_data).hexdigest()[:32]
        output_images.append(OutputImage(
            path=img_path,
            sha256=img_hash,
            width=render_package.generation_settings.width,
            height=render_package.generation_settings.height,
        ))

    # ── Step 8: Build manifest ─────────────────────────────────────
    return AnimaRunManifest(
        case_id=case_id,
        comfy_run_id=comfy_run_id,
        status="SUCCESS",
        workflow_template_id=render_package.workflow_binding.workflow_template_id or "anima_standard_t2i_v0",
        workflow_final_json_path=workflow_json_path,
        workflow_hash=template_hash,
        positive_prompt_node_id=pos_node_id,
        negative_prompt_node_id=neg_node_id,
        model_files=ModelFiles(
            unet=cfg.get("model_files", {}).get("unet", "anima-base-v1.0.safetensors"),
            clip=cfg.get("model_files", {}).get("clip", "qwen_3_06b_base.safetensors"),
            vae=cfg.get("model_files", {}).get("vae", "qwen_image_vae.safetensors"),
        ),
        generation_settings=render_package.generation_settings,
        seed=render_package.generation_settings.seed,
        output_images=output_images,
        logs=ComfyLogs(
            stdout_path="",
            stderr_path="",
            comfy_history_path=f"{comfy_url}/history/{prompt_id}",
        ),
    )


# ── Workflow injection ──────────────────────────────────────────────────

def _inject_prompts(
    workflow: Dict[str, Any],
    pos_node_id: str,
    neg_node_id: str,
    positive_prompt: str,
    negative_prompt: str,
) -> Dict[str, Any]:
    """Inject positive and negative prompt strings into the workflow JSON.

    Supports three formats:
    1. Flat dict (DB api_workflow): {"1": {class_type, inputs: {text: ...}}, ...}
    2. Standard export: {nodes: [{id, type, widgets_values}, ...], links: [...]}
    3. Legacy dict keyed by string IDs with inputs.text
    """
    wf = dict(workflow)

    # Format 1: Flat dict keyed by string node IDs (DB api_workflow format)
    # Detected by checking if keys are all string digits
    if all(str(k).isdigit() for k in wf.keys()):
        for nid_key, prompt in [(pos_node_id, positive_prompt), (neg_node_id, negative_prompt)]:
            if nid_key in wf:
                node = wf[nid_key]
                if isinstance(node, dict) and "inputs" in node:
                    node["inputs"]["text"] = prompt
                    _logger.info("Injected prompt into flat node %s (%d chars)", nid_key, len(prompt))
                else:
                    _logger.warning("Flat node %s has no inputs dict", nid_key)
            else:
                _logger.warning("Node %s not found in flat workflow", nid_key)
        return wf

    # Format 2: Standard ComfyUI format: 'nodes' array
    pos_id_int = int(pos_node_id)
    neg_id_int = int(neg_node_id)
    if "nodes" in wf and isinstance(wf["nodes"], list):
        for node in wf["nodes"]:
            nid = node.get("id")
            if nid == pos_id_int:
                if "widgets_values" in node and isinstance(node["widgets_values"], list) and node["widgets_values"]:
                    node["widgets_values"][0] = positive_prompt
                    _logger.info("Injected positive prompt into node %d (%d chars)", nid, len(positive_prompt))
            elif nid == neg_id_int:
                if "widgets_values" in node and isinstance(node["widgets_values"], list) and node["widgets_values"]:
                    node["widgets_values"][0] = negative_prompt
                    _logger.info("Injected negative prompt into node %d (%d chars)", nid, len(negative_prompt))
        return wf

    # Format 3: Legacy dict keyed by string node IDs
    for nid_key, prompt in [(pos_node_id, positive_prompt), (neg_node_id, negative_prompt)]:
        if nid_key in wf:
            node = wf[nid_key]
            if "inputs" in node and "text" in node["inputs"]:
                node["inputs"]["text"] = prompt
                _logger.info("Injected prompt into node %s (%d chars)", nid_key, len(prompt))
        else:
            _logger.warning("Node %s not found in workflow", nid_key)

    return wf


def _inject_settings(
    workflow: Dict[str, Any],
    sampler_node_id: str,
    latent_node_id: str,
    settings: GenerationSettings,
) -> Dict[str, Any]:
    """Inject generation settings into sampler and latent nodes.

    Supports flat dict format (DB api_workflow) and nodes array format.
    """
    wf = dict(workflow)

    # Flat dict format (DB api_workflow)
    if all(str(k).isdigit() for k in wf.keys()):
        if sampler_node_id in wf:
            node = wf[sampler_node_id]
            inputs = node.get("inputs", {})
            inputs["seed"] = settings.seed if settings.seed != 0 else int(time.time() * 1000) % (10**14)
            inputs["steps"] = settings.steps
            inputs["cfg"] = settings.cfg
            inputs["sampler_name"] = settings.sampler
            inputs["scheduler"] = settings.scheduler
            _logger.info("Injected settings into flat sampler node %s", sampler_node_id)
        if latent_node_id in wf:
            node = wf[latent_node_id]
            inputs = node.get("inputs", {})
            inputs["width"] = settings.width
            inputs["height"] = settings.height
            _logger.info("Injected settings into flat latent node %s", latent_node_id)
        return wf

    # Standard format: nodes array
    sampler_id = int(sampler_node_id)
    latent_id = int(latent_node_id)
    if "nodes" in wf and isinstance(wf["nodes"], list):
        for node in wf["nodes"]:
            nid = node.get("id")
            wv = node.get("widgets_values")
            if not isinstance(wv, list):
                continue
            if nid == sampler_id:
                if len(wv) >= 4:
                    wv[0] = settings.seed if settings.seed != 0 else int(time.time() * 1000) % (10**14)
                    wv[2] = settings.steps
                    wv[3] = settings.cfg
                if len(wv) >= 6:
                    wv[4] = settings.sampler
                    wv[5] = settings.scheduler
                _logger.info("Injected settings into sampler node %d", nid)
            elif nid == latent_id:
                if len(wv) >= 2:
                    wv[0] = settings.width
                    wv[1] = settings.height
                _logger.info("Injected settings into latent node %d", nid)
        return wf

    # Legacy format
    if sampler_node_id in wf:
        node = wf[sampler_node_id]
        inputs = node.get("inputs", {})
        if "seed" in inputs:
            inputs["seed"] = settings.seed if settings.seed != 0 else int(time.time() * 1000) % (10**14)
        if "steps" in inputs:
            inputs["steps"] = settings.steps
        if "cfg" in inputs:
            inputs["cfg"] = settings.cfg
    if latent_node_id in wf:
        node = wf[latent_node_id]
        inputs = node.get("inputs", {})
        if "width" in inputs:
            inputs["width"] = settings.width
        if "height" in inputs:
            inputs["height"] = settings.height
    return wf


# ── Workspace-to-API format conversion ──────────────────────────────────

def _convert_workspace_to_api(workspace: Dict[str, Any]) -> Dict[str, Any]:
    """Convert ComfyUI workspace format (with 'nodes' array) to API format.

    Workspace format (exported .json):
      {"nodes": [{"id": 1, "type": "KSampler", "inputs": [...], "widgets_values": [...]}],
       "links": [[link_id, origin_id, origin_slot, target_id, target_slot, type], ...]}

    API format (sent to /prompt):
      {"1": {"class_type": "KSampler", "inputs": {"seed": 42, ...}}}

    Link IDs in workspace are resolved through the links array to find
    the actual source node ID and output slot.
    """
    # Build link_id → (source_node_id, source_slot) map
    link_map: Dict[int, tuple] = {}
    raw_links = workspace.get("links", [])
    if raw_links and isinstance(raw_links, list):
        for link_entry in raw_links:
            if isinstance(link_entry, list) and len(link_entry) >= 4:
                lid = int(link_entry[0]) if isinstance(link_entry[0], (int, str)) else 0
                origin_id = link_entry[1]
                origin_slot = link_entry[2]
                link_map[lid] = (str(origin_id), int(origin_slot))
            elif isinstance(link_entry, dict):
                lid = link_entry.get("id", 0)
                link_map[lid] = (str(link_entry.get("origin_id", 0)), int(link_entry.get("origin_slot", 0)))

    api_wf: Dict[str, Any] = {}

    for node in workspace.get("nodes", []):
        nid = str(node["id"])
        class_type = node["type"]

        # Build inputs dict from workspace inputs array + widgets_values
        inputs: Dict[str, Any] = {}
        widget_idx = 0

        for inp in node.get("inputs", []):
            name = inp.get("name", "")
            link_id = inp.get("link")

            if link_id is not None:
                # Linked input: resolve link_id → [source_node_id, source_slot]
                lid_int = int(link_id) if isinstance(link_id, (int, str)) else 0
                src = link_map.get(lid_int)
                if src:
                    inputs[name] = [src[0], src[1]]
                else:
                    # Fallback: try direct node reference
                    inputs[name] = [str(link_id), 0]
            elif "widget" in inp:
                # Widget input: use corresponding widgets_values entry
                wv = node.get("widgets_values", [])
                if widget_idx < len(wv):
                    inputs[name] = wv[widget_idx]
                widget_idx += 1

        api_wf[nid] = {
            "inputs": inputs,
            "class_type": class_type,
        }

    return api_wf


# ── ComfyUI API interaction ─────────────────────────────────────────────

async def _queue_prompt(
    api_url: str,
    workflow: Dict[str, Any],
    timeout: int,
) -> str:
    """Send workflow to ComfyUI /prompt endpoint, return prompt_id."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        payload = {"prompt": workflow}
        resp = await client.post(f"{api_url}/prompt", json=payload)
        resp.raise_for_status()
        result = resp.json()

    if "node_errors" in result and result["node_errors"]:
        errors = result["node_errors"]
        error_msgs = []
        for node_id, err_data in errors.items():
            class_type = err_data.get("class_type", f"Node #{node_id}")
            for e in err_data.get("errors", []):
                error_msgs.append(f"[{class_type}]: {e.get('message', '')} {e.get('details', '')}")
        raise RuntimeError(f"ComfyUI node errors: {' | '.join(error_msgs)}")

    prompt_id = result.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"No prompt_id in response: {result}")

    _logger.info("Queued prompt %s on %s", prompt_id, api_url)
    return prompt_id


async def _poll_for_result(
    api_url: str,
    prompt_id: str,
    timeout: int,
) -> List[bytes]:
    """Poll ComfyUI /history/{prompt_id} until complete, return image bytes."""
    start_time = time.time()
    poll_interval = 2.0

    async with httpx.AsyncClient(timeout=30.0) as client:
        while time.time() - start_time < timeout:
            try:
                resp = await client.get(f"{api_url}/history/{prompt_id}")
                resp.raise_for_status()
                history = resp.json()
            except Exception as e:
                _logger.warning("History poll failed: %s — retrying...", e)
                await _async_sleep(poll_interval)
                continue

            if prompt_id in history:
                entry = history[prompt_id]
                outputs = entry.get("outputs", {})

                # Look for SaveImage node output
                images: List[bytes] = []
                for node_id, node_output in outputs.items():
                    if "images" in node_output:
                        for img_info in node_output["images"]:
                            filename = img_info["filename"]
                            subfolder = img_info.get("subfolder", "")
                            img_type = img_info.get("type", "output")

                            img_resp = await client.get(
                                f"{api_url}/view",
                                params={
                                    "filename": filename,
                                    "subfolder": subfolder,
                                    "type": img_type,
                                },
                            )
                            img_resp.raise_for_status()
                            images.append(img_resp.content)

                if images:
                    _logger.info("Result ready: %d images from prompt %s", len(images), prompt_id)
                    return images

                # Check for errors
                status_msg = entry.get("status", {})
                if isinstance(status_msg, dict):
                    status_str = status_msg.get("status_str", "")
                    if "error" in status_str.lower():
                        raise RuntimeError(f"ComfyUI execution error: {status_str}")

            # Backoff polling
            elapsed = time.time() - start_time
            if elapsed > 120:
                poll_interval = 5.0
            elif elapsed > 60:
                poll_interval = 3.0

            await _async_sleep(poll_interval)

    raise TimeoutError(f"Prompt {prompt_id} did not complete within {timeout}s")


async def _async_sleep(seconds: float) -> None:
    """Async sleep helper."""
    import asyncio
    await asyncio.sleep(seconds)


# ── Failure handling ────────────────────────────────────────────────────

def _build_failure_manifest(
    case_id: str,
    render_package: AnimaRenderPackage,
    stage: str,
    message: str,
) -> AnimaRunManifest:
    """Build a failure manifest when execution fails."""
    return AnimaRunManifest(
        case_id=case_id,
        comfy_run_id="",
        status="FAILED",
        workflow_template_id=render_package.workflow_binding.workflow_template_id or "",
        failure=RunFailure(stage=stage, message=message),
    )


# ── Config ──────────────────────────────────────────────────────────────

def _resolve_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    defaults = {
        "model_files": {
            "unet": "diffusion_models/anima-base-v1.0.safetensors",
            "clip": "text_encoders/qwen_3_06b_base.safetensors",
            "vae": "vae/qwen_image_vae.safetensors",
        },
        "sampler_node_id": "6",
        "latent_node_id": "4",
    }
    if config:
        defaults.update(config)
    return defaults


# ── Convenience ─────────────────────────────────────────────────────────

def inject_prompts_sync(
    workflow_path: str,
    positive_prompt: str,
    negative_prompt: str,
    output_path: Optional[str] = None,
    pos_node_id: str = "7",
    neg_node_id: str = "5",
) -> str:
    """
    Synchronous helper: inject prompts and save the workflow.
    Returns the path to the modified workflow JSON.

    Useful for manual testing: prepare a workflow for manual ComfyUI loading.
    """
    with open(workflow_path, "r", encoding="utf-8") as f:
        workflow = json.load(f)

    workflow = _inject_prompts(workflow, pos_node_id, neg_node_id, positive_prompt, negative_prompt)

    if output_path is None:
        base = os.path.splitext(workflow_path)[0]
        output_path = f"{base}_injected.json"

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(workflow, f, ensure_ascii=False, indent=2)

    _logger.info("Saved injected workflow to %s", output_path)
    return output_path
