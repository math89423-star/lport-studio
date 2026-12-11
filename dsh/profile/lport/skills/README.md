# L-Port 运行时技能

本目录由 `scripts/sync-skills.sh` 从 `Agent-Skills` 生成，**不要手改**。
清单在 `dsh/profile/lport/skills.list`，正文只在 `Agent-Skills/skills/tool/lport-*/` 维护。

```bash
bash scripts/sync-skills.sh
```

容器启动时 `app/backend/entrypoint.sh` 会把这些技能复制到
`$DSH_HOME/profiles/lport/skills`，并保留用户已停用的技能状态。
