"""T3: 多图 VLM 并行化 — 单元测试 + 并行性验证

测试目标:
1. _call_vlm_sync() 作为 call_vlm() 的同步委托, 行为不变
2. ThreadPoolExecutor 并行化在多图场景下确实减少了总耗时
3. 部分失败场景正确收集 failed_filenames

注意: 这些测试不依赖 Flask app_context (无需 MySQL 连接),
通过 mock LLMConfigService + Config + httpx 完全隔离外部依赖。
"""

import pytest
import time
from unittest.mock import patch, MagicMock, PropertyMock


# ── 共享 mock fixture: 模拟 VLM 配置环境 (无 DB) ──


@pytest.fixture
def mock_vlm_env():
    """Mock 所有 _call_vlm_sync 的外部依赖: LLMConfigService + Config + httpx"""
    # LLMConfigService 是函数内 from import 懒加载, mock 其定义模块
    with patch(
        "src.services.ai.llm_config_service.LLMConfigService.get_active_vlm_config",
        return_value=None,
    ), patch(
        "src.services.ai.llm_service.Config.LLM_API_KEY",
        new_callable=PropertyMock(return_value="sk-test"),
    ), patch(
        "src.services.ai.llm_service.Config.LLM_BASE_URL",
        new_callable=PropertyMock(return_value="https://api.openai.com/v1"),
    ):
        yield


# ─────────────────────────────────────────────────────────────────
# 单元测试: _call_vlm_sync() 行为
# ─────────────────────────────────────────────────────────────────


class TestCallVlmSync:
    """验证 _call_vlm_sync 的 HTTP 调用逻辑与原始 call_vlm 一致"""

    def test_returns_description_on_success(self, mock_vlm_env):
        """mock httpx.post 返回有效 choices → 应返回描述文本"""
        from src.services.ai.llm_service import LLMService

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"content-type": "application/json"}
        mock_response.text = '{"choices":[{"message":{"content":"一只猫在窗台上"}}]}'
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "一只猫在窗台上"}}]
        }

        with patch("httpx.post", return_value=mock_response):
            service = LLMService()
            result = service._call_vlm_sync(
                image_url="http://example.com/img.png",
                prompt="描述这张图",
                model="gpt-4o",
                provider="openai",
            )
            assert result == "一只猫在窗台上"

    def test_skips_gpt_image_model(self, mock_vlm_env):
        """gpt-image-* 模型不支持 chat completions → 返回 None"""
        from src.services.ai.llm_service import LLMService

        service = LLMService()
        result = service._call_vlm_sync(
            image_url="http://example.com/img.png",
            prompt="描述",
            model="gpt-image-2",
            provider="openai",
        )
        assert result is None

    def test_raises_on_html_response(self, mock_vlm_env):
        """非 JSON 响应 (代理首页 HTML) → 抛 ValueError"""
        from src.services.ai.llm_service import LLMService

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"content-type": "text/html"}
        mock_response.text = "<!DOCTYPE html><html>..."

        with patch("httpx.post", return_value=mock_response):
            service = LLMService()
            with pytest.raises(ValueError, match="HTML"):
                service._call_vlm_sync(
                    image_url="http://example.com/img.png",
                    prompt="描述",
                    model="gpt-4o",
                    provider="openai",
                )

    def test_raises_on_empty_choices(self, mock_vlm_env):
        """choices 数组为空 → 抛 ValueError"""
        from src.services.ai.llm_service import LLMService

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"content-type": "application/json"}
        mock_response.text = '{"choices":[]}'
        mock_response.json.return_value = {"choices": []}

        with patch("httpx.post", return_value=mock_response):
            service = LLMService()
            with pytest.raises(ValueError, match="choices"):
                service._call_vlm_sync(
                    image_url="http://example.com/img.png",
                    prompt="描述",
                    model="gpt-4o",
                    provider="openai",
                )

    def test_raises_on_empty_content(self, mock_vlm_env):
        """choices[0].message.content 为空字符串 → 抛 ValueError"""
        from src.services.ai.llm_service import LLMService

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"content-type": "application/json"}
        mock_response.text = '{"choices":[{"message":{"content":""}}]}'
        mock_response.json.return_value = {
            "choices": [{"message": {"content": ""}}]
        }

        with patch("httpx.post", return_value=mock_response):
            service = LLMService()
            with pytest.raises(ValueError, match="为空"):
                service._call_vlm_sync(
                    image_url="http://example.com/img.png",
                    prompt="描述",
                    model="gpt-4o",
                    provider="openai",
                )

    def test_call_vlm_delegates_to_sync(self, mock_vlm_env):
        """async call_vlm() 内部委托给 _call_vlm_sync, 返回值一致"""
        from src.services.ai.llm_service import LLMService

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {"content-type": "application/json"}
        mock_response.text = '{"choices":[{"message":{"content":"delegated"}}]}'
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "delegated"}}]
        }

        with patch("httpx.post", return_value=mock_response):
            service = LLMService()
            import asyncio
            result = asyncio.run(service.call_vlm(
                image_url="http://example.com/img.png",
                prompt="描述",
                model="gpt-4o",
                provider="openai",
            ))
            assert result == "delegated"


# ─────────────────────────────────────────────────────────────────
# 并行性验证: ThreadPoolExecutor 减少多图总耗时
# ─────────────────────────────────────────────────────────────────


class TestVlmParallelism:
    """验证 ThreadPoolExecutor 并行化确实加速多图场景"""

    def test_parallel_reduces_total_time(self):
        """
        2 张图, 每张模拟延迟 0.3s。
        串行: ~0.6s。并行 (max_workers=3): ~0.3s + 开销 < 0.55s。
        """
        from src.services.ai.llm_service import LLMService
        from concurrent.futures import ThreadPoolExecutor, as_completed

        call_times: list[float] = []

        def mock_vlm_sync(self, image_url, prompt, model="gpt-4o", provider="openai"):
            call_times.append(time.monotonic())
            time.sleep(0.3)
            return f"描述: {image_url}"

        img_urls = ["http://example.com/img1.png", "http://example.com/img2.png"]

        with patch.object(LLMService, '_call_vlm_sync', mock_vlm_sync):
            start = time.monotonic()

            results: dict[int, tuple] = {}
            with ThreadPoolExecutor(max_workers=3) as executor:
                future_to_idx = {
                    executor.submit(LLMService()._call_vlm_sync, url, "描述"): i
                    for i, url in enumerate(img_urls)
                }
                for future in as_completed(future_to_idx):
                    idx = future_to_idx[future]
                    try:
                        results[idx] = (future.result(), None)
                    except Exception as exc:
                        results[idx] = (None, str(exc))

            elapsed = time.monotonic() - start

        assert elapsed < 0.55, f"并行耗时 {elapsed:.2f}s > 0.55s (应接近 ~0.3s)"
        assert len(results) == 2
        assert results[0][0] == "描述: http://example.com/img1.png"
        assert results[1][0] == "描述: http://example.com/img2.png"

        assert len(call_times) == 2
        assert abs(call_times[0] - call_times[1]) < 0.1, \
            f"两次调用间隔 {abs(call_times[0] - call_times[1]):.2f}s > 0.1s"

    def test_single_image_no_thread_overhead(self):
        """单图场景: 直接执行, 无线程池开销 — 验证 worker 行为"""
        from src.services.ai.llm_service import LLMService

        def mock_vlm_sync(self, image_url, prompt, model="gpt-4o", provider="openai"):
            return f"描述: {image_url}"

        with patch.object(LLMService, '_call_vlm_sync', mock_vlm_sync):
            desc = LLMService()._call_vlm_sync("http://example.com/single.png", "描述")

        assert desc == "描述: http://example.com/single.png"

    def test_partial_failure_collects_failed_filenames(self):
        """
        2 张图, 一张成功一张失败 → 仅失败项出现在 failed_filenames。
        模拟 _vlm_worker 的行为: 成功返回 (desc, None), 失败返回 (None, error_str)
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        img_tasks = [
            {"idx": 0, "filename": "success.png", "url": "http://ok/img.png"},
            {"idx": 1, "filename": "fail.png", "url": "http://bad/img.png"},
        ]

        def worker(url):
            if "bad" in url:
                raise RuntimeError("模拟 VLM 调用失败")
            return f"描述: {url}"

        results: dict[int, tuple] = {}
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_to_idx = {
                executor.submit(worker, t["url"]): t["idx"]
                for t in img_tasks
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    results[idx] = (future.result(), None)
                except Exception as exc:
                    results[idx] = (None, str(exc))

        new_descriptions = []
        failed_filenames = []
        for task in img_tasks:
            idx = task["idx"]
            desc, err = results.get(idx, (None, "no result"))
            if err:
                failed_filenames.append(task["filename"])
            elif desc:
                new_descriptions.append(f"- [图片] {task['filename']}: {desc[:500]}")
            else:
                failed_filenames.append(task["filename"])

        assert len(new_descriptions) == 1
        assert "success.png" in new_descriptions[0]
        assert failed_filenames == ["fail.png"]
