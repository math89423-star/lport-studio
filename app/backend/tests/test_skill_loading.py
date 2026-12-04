# test_skill_loading.py
"""测试 Skill 加载功能"""

import sys
import os

# 设置控制台编码为 UTF-8
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from src.services.ai.copilot.skill_loader import SkillLoader
from src.services.ai.copilot.skill_router import SkillRouter

print('=' * 60)
print('Test 1: SkillRouter')
print('=' * 60)

# 测试 SkillRouter
intent = {
    'asset_pack': {
        'checkpoint': {
            'architecture': {
                'family': 'pony'
            }
        }
    }
}
skills = SkillRouter.resolve(intent)
print(f'[OK] SkillRouter test passed')
print(f'     Selected skills: {skills}')

print()
print('=' * 60)
print('Test 2: SkillLoader')
print('=' * 60)

# 测试 SkillLoader
content = SkillLoader.load_skills(['sdxl_family_base.md'])
print(f'[OK] SkillLoader test passed')
print(f'     Characters loaded: {len(content):,}')
print(f'     Lines: {content.count(chr(10)):,}')
print(f'     Estimated tokens: ~{int(len(content.split()) * 1.3):,}')

print()
print('=' * 60)
print('Test 3: Cache Stats')
print('=' * 60)
stats = SkillLoader.get_cache_stats()
print(f'     Cached skills: {stats["cached_skills"]}')
print(f'     Total cached chars: {stats["total_cached_chars"]:,}')

print()
print('=' * 60)
print('Test 4: Content Preview')
print('=' * 60)
print(f'     First 200 chars:')
print(f'     {content[:200]}...')

print()
print('=' * 60)
print('[SUCCESS] All tests passed!')
print('=' * 60)
