# backend/tests/test_config_backward_compatibility.py
"""
测试配置向后兼容性
确保旧的 APP_MODE/TOC_DATABASE_URL/TOB_DATABASE_URL 仍然可用
"""
import os
import pytest
import warnings


class TestConfigBackwardCompatibility:
    """测试配置向后兼容性"""

    def test_new_variable_desktop(self, monkeypatch):
        """测试新变量 DEPLOYMENT_MODE=desktop"""
        monkeypatch.setenv('DEPLOYMENT_MODE', 'desktop')
        monkeypatch.delenv('APP_MODE', raising=False)

        # 重新加载配置
        from importlib import reload
        from src.core import config
        reload(config)

        assert config.Config.DEPLOYMENT_MODE == 'desktop'
        assert config.Config.APP_MODE == 'desktop'  # 向后兼容别名

    def test_new_variable_server(self, monkeypatch):
        """测试新变量 DEPLOYMENT_MODE=server"""
        monkeypatch.setenv('DEPLOYMENT_MODE', 'server')
        monkeypatch.delenv('APP_MODE', raising=False)

        from importlib import reload
        from src.core import config
        reload(config)

        assert config.Config.DEPLOYMENT_MODE == 'server'
        assert config.Config.APP_MODE == 'server'

    def test_old_variable_toc_with_warning(self, monkeypatch):
        """测试旧变量 APP_MODE=toc（应该有警告并转换为 desktop）"""
        monkeypatch.delenv('DEPLOYMENT_MODE', raising=False)
        monkeypatch.setenv('APP_MODE', 'toc')

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            from importlib import reload
            from src.core import config
            reload(config)

            # 验证转换
            assert config.Config.DEPLOYMENT_MODE == 'desktop'

            # 验证警告
            assert len(w) >= 1
            assert issubclass(w[0].category, DeprecationWarning)
            assert "'toc' 已废弃" in str(w[0].message)

    def test_old_variable_tob_with_warning(self, monkeypatch):
        """测试旧变量 APP_MODE=tob（应该有警告并转换为 server）"""
        monkeypatch.delenv('DEPLOYMENT_MODE', raising=False)
        monkeypatch.setenv('APP_MODE', 'tob')

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            from importlib import reload
            from src.core import config
            reload(config)

            assert config.Config.DEPLOYMENT_MODE == 'server'
            assert len(w) >= 1
            assert issubclass(w[0].category, DeprecationWarning)
            assert "'tob' 已废弃" in str(w[0].message)

    def test_old_value_toc_with_warning(self, monkeypatch):
        """测试旧值 DEPLOYMENT_MODE=toc（应该有警告并转换为 desktop）"""
        monkeypatch.setenv('DEPLOYMENT_MODE', 'toc')

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            from importlib import reload
            from src.core import config
            reload(config)

            assert config.Config.DEPLOYMENT_MODE == 'desktop'
            assert len(w) >= 1

    def test_database_url_priority(self, monkeypatch):
        """测试数据库 URL 优先级：新变量 > 旧变量"""
        monkeypatch.setenv('DEPLOYMENT_MODE', 'desktop')
        monkeypatch.setenv('DESKTOP_DATABASE_URL', 'sqlite:///new.db')
        monkeypatch.setenv('TOC_DATABASE_URL', 'sqlite:///old.db')

        from importlib import reload
        from src.core import config
        reload(config)

        # 应该使用新变量
        assert 'new.db' in config.Config.SQLALCHEMY_DATABASE_URI

    def test_database_url_fallback(self, monkeypatch):
        """测试数据库 URL 回退：如果新变量不存在，使用旧变量"""
        monkeypatch.setenv('DEPLOYMENT_MODE', 'desktop')
        monkeypatch.delenv('DESKTOP_DATABASE_URL', raising=False)
        monkeypatch.setenv('TOC_DATABASE_URL', 'sqlite:///old.db')

        from importlib import reload
        from src.core import config
        reload(config)

        # 应该回退到旧变量
        assert 'old.db' in config.Config.SQLALCHEMY_DATABASE_URI

    def test_celery_config_desktop(self, monkeypatch):
        """测试 desktop 模式的 Celery 配置"""
        monkeypatch.setenv('DEPLOYMENT_MODE', 'desktop')

        from importlib import reload
        from src.core import config
        reload(config)

        assert config.Config.CELERY_BROKER_URL is None
        assert config.Config.CELERY_RESULT_BACKEND is None

    def test_celery_config_server(self, monkeypatch):
        """测试 server 模式的 Celery 配置"""
        monkeypatch.setenv('DEPLOYMENT_MODE', 'server')
        monkeypatch.setenv('CELERY_BROKER_URL', 'amqp://test')

        from importlib import reload
        from src.core import config
        reload(config)

        assert config.Config.CELERY_BROKER_URL == 'amqp://test'
        assert config.Config.CELERY_RESULT_BACKEND is not None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
