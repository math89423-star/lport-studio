# Community Skill 贡献指南

欢迎画师贡献你的独门配方到 L-Port Skill Library！

## 贡献要求

1. **必须是你自己验证过的配方** - `verified_by_user: true` 表示你对配方质量负责
2. **至少包含 1 个完整的示范配方** - 包含 checkpoint、LoRA、提示词、参数、验证结果
3. **遵循 Skill 文件格式规范** - 参考 `../README.md`

## 提交流程

1. 在 `community/` 目录创建 `your_skill_name.md` 文件
2. 按格式编写内容（参考 `../core/` 下的示例）
3. 提交 PR，标题格式: `[Community Skill] Add <skill_id>`
4. 简单 Review 后合并

## 示例

参考 `../core/character_anchored_with_lora.md` 的结构。

## 注意事项

- Community Skill 的 `skill_type` 必须为 `community`
- `author` 填写你的 GitHub 用户名或画师名
- 不要修改 `core/` 目录下的官方 Skill

---

**有问题？** 在 GitHub Issues 提问或加入 Discord 社区讨论。
