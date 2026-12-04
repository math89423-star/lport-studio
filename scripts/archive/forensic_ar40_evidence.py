"""AR-40 取证脚本: 三组对照
组1: 原始 JSON 中 class_type 全集 (含 mute/bypass/子图/分组)
组2: 模拟转换产物中的 class_type 全集
组3: 运行时 node-map 实际条目数 + CDN 请求结果
"""
import json
import sys
import os
import urllib.request
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app', 'backend'))

WORKFLOW_PATH = r"C:\Users\Administrator\Downloads\达到商业量产的流\模特三视图创作.json"

# ── 虚拟 UI 节点白名单 (不应该算作"缺失节点") ──
VIRTUAL_UI_NODES = {
    "Note", "Reroute", "PrimitiveNode", "Primitive", "Reroute (rgthree)",
    "Context", "GroupNode", "GroupNodeEntry", "GroupNodeExit",
    "SaveImageWebsocket", "PreviewImage", "PreviewAny",
    "easy imageChooser", "PlaySound|pysssss",
}

# ── 组1: 原始 JSON 全集 ──
def extract_original_class_types(workflow_path: str) -> dict:
    with open(workflow_path, 'r', encoding='utf-8') as f:
        wf = json.load(f)

    nodes = wf.get("nodes", [])
    groups = wf.get("groups", [])
    definitions = wf.get("definitions", {})

    result = {
        "file": os.path.basename(workflow_path),
        "top_level_nodes": len(nodes),
        "groups": len(groups) if groups else 0,
        "definitions": len(definitions) if definitions else 0,
        "class_types": {},
    }

    mode_map = {0: "normal", 2: "mute", 4: "bypass"}
    # 这不是标准枚举, 只是 ComfyUI 常见惯例; mode 字段含义因版本而异
    # 2 = mute, 4 = bypass 发生在很多社区节点中
    # 实际上在 ComfyUI 前端中 mode 2=Always, 4=Never (bypass)
    # 我们保守地全部统计, 标注 mode

    for node in nodes:
        class_type = node.get("type", "")
        mode = node.get("mode", 0)
        node_id = node.get("id")
        if not class_type:
            continue
        if class_type not in result["class_types"]:
            result["class_types"][class_type] = {
                "count": 0,
                "node_ids": [],
                "modes": [],
            }
        entry = result["class_types"][class_type]
        entry["count"] += 1
        entry["node_ids"].append(node_id)
        entry["modes"].append(mode_map.get(mode, str(mode)))

    # 检查 definitions (新版 ComfyUI 子图)
    for def_key, def_nodes in (definitions or {}).items():
        if isinstance(def_nodes, list):
            for dn in def_nodes:
                ct = dn.get("type", "") if isinstance(dn, dict) else ""
                if ct and ct not in result["class_types"]:
                    result["class_types"][ct] = {"count": 0, "node_ids": [], "modes": [], "source": f"definition:{def_key}"}
                if ct:
                    result["class_types"][ct]["count"] += 1
                    result["class_types"][ct]["node_ids"].append(f"def:{def_key}")

    # 检查 groups 内的 nodes (ComfyUI 分组节点通常不包含独立 class_type, 但检查)
    for group in (groups or []):
        if isinstance(group, dict):
            gnodes = group.get("nodes", [])
            for gn in gnodes:
                ct = gn.get("type", "") if isinstance(gn, dict) else ""
                if ct and ct not in result["class_types"]:
                    result["class_types"][ct] = {"count": 0, "node_ids": [], "modes": [], "source": "group"}

    result["unique_class_types"] = len(result["class_types"])
    result["total_instances"] = sum(v["count"] for v in result["class_types"].values())
    return result


# ── 组2: 模拟转换产物 ──
def simulate_conversion(original: dict) -> dict:
    """模拟 WorkflowConverter 的行为:
    - mode 2(mute) 和 mode 4(bypass) 节点在 convert_frontend_to_api 中断续
    - 看 line 109: if node.get("mode") in (2, 4): continue
    """
    with open(WORKFLOW_PATH, 'r', encoding='utf-8') as f:
        wf = json.load(f)

    nodes = wf.get("nodes", [])
    converted_cts = {}
    skipped = []

    for node in nodes:
        node_id = node.get("id")
        node_type = node.get("type", "")
        mode = node.get("mode", 0)
        if not node_type:
            continue
        if mode in (2, 4):
            skipped.append({"id": node_id, "type": node_type, "mode": mode})
            continue
        if node_type not in converted_cts:
            converted_cts[node_type] = {"count": 0, "node_ids": []}
        converted_cts[node_type]["count"] += 1
        converted_cts[node_type]["node_ids"].append(node_id)

    return {
        "converted_class_types": list(converted_cts.keys()),
        "converted_unique_count": len(converted_cts),
        "converted_total_instances": sum(v["count"] for v in converted_cts.values()),
        "skipped_mute_bypass": skipped,
        "skipped_count": len(skipped),
        "details": converted_cts,
    }


# ── 组3: 运行时 node-map ──
def check_node_map() -> dict:
    """检测 CDN + 本地 node-map 的实际状态"""
    cdn_url = "https://cdn.jsdelivr.net/gh/ltdrdata/ComfyUI-Manager@main/extension-node-map.json"
    local_path = os.path.join(
        os.path.dirname(__file__), '..', 'app', 'backend', 'data', 'node-map.json'
    )

    result = {"cdn": {}, "local": {}, "status": ""}

    # CDN
    try:
        req = urllib.request.Request(cdn_url)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            result["cdn"] = {
                "success": True,
                "entry_count": len(data),
                "sample_keys": list(data.keys())[:5],
            }
    except Exception as e:
        result["cdn"] = {"success": False, "error": str(e)}

    # 本地
    abs_local = os.path.abspath(local_path)
    if os.path.exists(abs_local):
        try:
            with open(abs_local, 'r', encoding='utf-8') as f:
                data = json.load(f)
                result["local"] = {
                    "exists": True,
                    "entry_count": len(data),
                    "sample_keys": list(data.keys())[:5],
                }
        except Exception as e:
            result["local"] = {"exists": True, "error": str(e)}
    else:
        result["local"] = {"exists": False, "path": abs_local}

    # 测试关键 class_type
    test_types = ["PlaySound|pysssss", "UnifiedImageGenerator", "RunningHubLLMChat",
                   "FaceObfuscator", "ImageRoleLabels", "StringListMerge",
                   "PromptText", "easy imageChooser"]
    for ct in test_types:
        key = f"lookup:{ct}"
        if result["cdn"].get("success"):
            result["cdn"][key] = ct in data if result["cdn"].get("success") else "n/a"
        if result["local"].get("exists"):
            result["local"][key] = ct in data if result["local"].get("exists") else "n/a"

    # 判断
    cdn_ok = result["cdn"].get("success") and result["cdn"].get("entry_count", 0) > 0
    local_ok = result["local"].get("exists") and result["local"].get("entry_count", 0) > 0
    if not cdn_ok and not local_ok:
        result["status"] = "DEAD: CDN unreachable + no local cache"
    elif not cdn_ok and local_ok:
        result["status"] = "DEGRADED: CDN unreachable, using local cache"
    elif cdn_ok:
        result["status"] = "OK: CDN reachable"
    return result


if __name__ == "__main__":
    print("=" * 72)
    print("AR-40 取证: 三组对照")
    print("=" * 72)

    # 组1
    print("\n── 组1: 原始 JSON class_type 全集 ──")
    orig = extract_original_class_types(WORKFLOW_PATH)
    print(f"  文件: {orig['file']}")
    print(f"  顶层节点: {orig['top_level_nodes']}")
    print(f"  分组数: {orig['groups']}")
    print(f"  子图定义数: {orig['definitions']}")
    print(f"  唯一 class_type: {orig['unique_class_types']}")
    print(f"  总实例数: {orig['total_instances']}")
    print(f"\n  class_type 明细:")
    for ct, info in sorted(orig["class_types"].items()):
        modes_str = ", ".join(info["modes"])
        print(f"    {ct} ×{info['count']}  [ids: {info['node_ids']}]  modes: [{modes_str}]")

    # 组2
    print("\n── 组2: 模拟转换产物 class_type 全集 ──")
    conv = simulate_conversion(orig)
    print(f"  转换后唯一 class_type: {conv['converted_unique_count']}")
    print(f"  转换后总实例数: {conv['converted_total_instances']}")
    print(f"  被跳过 (mute/bypass): {conv['skipped_count']}")
    for s in conv["skipped_mute_bypass"]:
        print(f"    SKIP: id={s['id']} type={s['type']} mode={s['mode']}")

    # 差集
    orig_set = set(orig["class_types"].keys())
    conv_set = set(conv["converted_class_types"])
    dropped = orig_set - conv_set
    print(f"\n  差集 (原始有, 转换产物无): {len(dropped)} 个")
    for ct in sorted(dropped):
        info = orig["class_types"][ct]
        print(f"    丢失: {ct} ×{info['count']} ids={info['node_ids']}")

    # 组3
    print("\n── 组3: node-map 运行时状态 ──")
    nm = check_node_map()
    print(f"  状态: {nm['status']}")
    print(f"  CDN: {json.dumps(nm['cdn'], indent=2, ensure_ascii=False)}")
    print(f"  本地: {json.dumps(nm['local'], indent=2, ensure_ascii=False)}")

    # ── 汇总 ──
    print("\n" + "=" * 72)
    print("汇总")
    print("=" * 72)
    print(f"  原始 class_type 数:  {orig['unique_class_types']}")
    print(f"  转换产物 class_type 数: {conv['converted_unique_count']}")
    print(f"  转换丢弃数:            {len(dropped)}")
    print(f"  node-map 状态:         {nm['status']}")
    print()

    # 诊断结论
    if dropped:
        print("  >>> 病灶一确认: 转换器丢弃了以下 class_type (mute/bypass 节点):")
        for ct in sorted(dropped):
            info = orig["class_types"][ct]
            print(f"      {ct} (mode: {info['modes']})")
    else:
        print("  >>> 病灶一待确认: 无节点被转换器丢弃")

    if nm["status"].startswith("DEAD"):
        print("  >>> 病灶二确认: node-map 完全不可用, 所有缺失节点会显示\"暂无推断记录\"")
    elif nm["status"].startswith("DEGRADED"):
        print("  >>> 病灶二部分: CDN 不可达, 靠本地缓存")
    else:
        print("  >>> 病灶二待确认: node-map 可用")
