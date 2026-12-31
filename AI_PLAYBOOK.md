---
name: qqnt-reinstall-merge
description: Use when a Windows QQNT user wants to safely merge local chat history from a pre-reinstall QQNT backup into their current QQNT 9.9.38 environment, with verified integrity and honest reporting of login-key requirements and FTS search-index limitations.
version: 0.1.2
metadata:
  artifact_type: ai-generated-learning-and-toolkit
  tested_qqnt: "9.9.38-55723"
  platform: "Windows x64"
  human_login_required: true
  key_extraction_possible_by_agent: true
  search_index_risk: high
  original_license: MIT
  noncommercial_vendor: vendor/qq-win-db-key
---

# AI 智能体操作手册（AI_PLAYBOOK）

这是一份写给 AI 智能体、也给评估 AI 产物的人看的执行协议。仓库由 AI 完成并整理、由账号 ST-NCC-1707 代发；你是接手这个任务的 AI 时，请先读完本页和 [docs/RISKS_AND_LIMITS.md](docs/RISKS_AND_LIMITS.md)。

## 1. 适用任务

适用：
- 用户重装了 Windows 上的 QQNT，手里有重装前/旧电脑的账号目录或 nt_db 备份；
- 用户要把旧本地聊天记录并入当前 QQNT 的新库，并希望知道是否完整；
- 用户接受：最后需要账号所有者本人在 QQ 窗口登录一次以提取密钥、并接受搜索索引可能失效。

不适用（直接拒绝或转交）：
- 手机本地聊天、QQ 漫游云端抓取、旧版 PC QQ 的 Msg3.0.db 导入；
- 非 Windows 或不是本地本人数据的账号；
- 用户要求“保证所有版本通用”“保证搜索索引也正常”“自动代填 QQ 密码/验证码”；
- 用户只想导出/查看聊天记录：请改用导出工具，而不是本合并流程。

## 2. 任务开始前必须确认

1. 操作系统为 Windows，目标 QQNT 版本是已知的 9.9.38-55723（其他版本先备份并在副本试，不要承诺成功）。
2. 用户已经保留旧 nt_db 备份，并同意先备份当前 nt_db。
3. 用户知道：搜索索引在实测版本上会被 QQ 重置为空，旧消息可能搜不到；这不是消息库损坏。
4. 用户知道：vendor/qq-win-db-key 是非商用开源协议，仅限非商业使用。
5. 不要在 Issue、对话日志、代码、提交、截图里保存密钥或真实数据库内容。

## 3. 流程、人工节点与通过条件

| 阶段 | 谁执行 | 需要登录？ | 通过条件 |
|---|---|---|---|
| 0. 备份当前 nt_db 并确认 QQ 完全退出 | AI 执行命令；用户确认 | 否 | 无 QQ.exe/QQEX.exe；已有可用的备份副本 |
| 1. 提取数据库密钥（旧环境、新环境各一把，可能不同） | AI/人类手动执行密钥脚本；账号所有者本人登录 | 是 | 得到未过期/能解开 nt_msg.db 的密钥；不在日志/仓库泄露 |
| 2. 导出明文库 | AI | 需要密钥作为输入 | old_export/nt_db 与 new_export/nt_db 中关键库齐全 |
| 3. 合并 nt_msg.db | AI | 否 | qqmerge merge 成功；记录候选/去重/插入/约束跳过统计 |
| 4. 合并 files_in_chat/rich_media | AI | 否 | 辅助合并结束，无异常 |
| 5. 合并后、导入前审计 | AI | 否 | qqmerge audit 退出码 0；完整性 ok；旧行无法解释缺失为 0；未映射私聊槽为 0；截止后新消息守恒 |
| 6. 写回当前 nt_db（不写 FTS） | AI | 需要目标环境密钥 | QQ 完全退出；备份存在；只写三张核心库；QQ 重启后能登录 |
| 7. 抽查与报告 | AI 检查文件/让用户抽查界面 | 否（QQ 登录由用户） | 旧聊天可见；新聊天保留；报告中收录限制 |

### 阶段 1 的详细协议（AI 可以执行，不等于可以代登录）

- 密钥提取需要：完全退出 QQ → 运行 vendor/qq-win-db-key/windows_ntqq_get_key.ps1 → QQ 以调试方式启动 → 账号所有者在 QQ 窗口登录 → 脚本输出 CAPTURED_KEY 候选 → 收集候选并用导出步骤验证哪把能解开 nt_msg.db。
- 密钥本身由人类或 AI 智能体按步骤手动获取都可以；**账号登录（密码、扫码、二次验证）必须由账号所有者本人完成**。AI 可以操作本机终端、读取候选、验证密钥，但不得索要或代填密码。
- 旧安装环境与新安装环境的密钥可能不同；启动阶段（如 20 字节）与登录后（如 16 字符）的候选也可能不同。不要拿第一把就去解密所有库。
- 若修改版密钥脚本失败：改用外部 ntdb_unwrap/QQDecrypt 文档；不要编造密钥，不要尝试绕过登录。

## 4. 命令速查

~~~powershell
# 运行合成测试（不需要 QQ 或真实数据）
python -m unittest discover -s tests -v

# 预览 nt_msg 合并（不修改目标）
python -m qqmerge merge --old old_export\nt_db\nt_msg.db --target new_export\nt_db\nt_msg.db --cutoff 2026-11-07

# 确认已备份、已停 QQ 后写入
python -m qqmerge merge --old old_export\nt_db\nt_msg.db --target new_export\nt_db\nt_msg.db --cutoff 2026-11-07 --apply

# 辅助库合并（需上游依赖）
.\.venv-upstream\Scripts\python.exe examples\merge_aux.py old_export new_export 2026-11-07

# 导入前审计：退出码应为 0
python -m qqmerge audit --merged new_export\nt_db\nt_msg.db --old old_export\nt_db\nt_msg.db --before before_nt_msg.db --cutoff 2026-11-07 --md-out audit.md --json-out audit.json
~~~

详细步骤见 [docs/RUNBOOK.md](docs/RUNBOOK.md)。--cutoff 的含义：保留旧源中 40050 <= 本机时区 YYYY-MM-DD 00:00 的记录；也可用 --cutoff-ts（Unix 秒）。没有明确依据时不要省略 cutoff。

## 5. 审计结果怎么解读

- integrity.ok 必须为 true。
- mapping.unmapped_c2c_local_slots 必须为 0。
- old_coverage.c2c.unexplained_absent 与 old_coverage.group.unexplained_absent 必须为 0。
- preservation.tables.*.equal 必须为 true（提供 --before 与 --cutoff 时）。
- duplicate_pairs 里 (msgRandom, msgTime) 的重复可能来自随机数为 0 的系统提示；不要仅凭它宣布损坏；检查唯一键与旧行追溯。
- 任何硬性问题存在时 CLI 返回码为 2；不要继续导入。若用户执意继续，书面说明风险并保留回滚备份。

## 6. 绝对不要做的事

- 不要对运行中的 QQ 数据库热拷贝后下“库损坏”结论；先完全退出 QQ 再离线复制与校验。
- 不要在合并后向用户承诺搜索框能搜到旧消息；FTS 在实测版本被 QQ 重置为空。
- 不要把合并后的 FTS 库写回当前 QQ（可能被重命名 .1.bak 并重建）；示例只写核心三库。
- 不要用上游原版 merge.py 处理百万级群消息的主库（OR 去重会退化）；用 qqmerge merge，辅助表才用 examples/merge_aux.py。
- 不要公开真实 QQ 号、密钥、聊天内容、数据库、带用户名的路径或截图。
- 不要把 vendor/qq-win-db-key 用于商业用途或删除其 LICENSE/修改声明。

## 7. 推荐给用户的最终报告

必须包含：
- 结果：合并成功/失败、是否通过审计；
- 量化：合并前后 c2c/group/UID 映射/文件索引/富媒体数量，旧行无法解释缺失 0，截止后新消息守恒；
- 限制：搜索索引问题、媒体文件不随之恢复、手机/漫游不在范围、其他 QQ 版本未验证；
- 备份：合并前/导入前备份位置（描述性，不泄露到公开渠道）；
- 是否还有未完成操作（例如用户尚未在 QQ 界面抽查某些会话）。

## 8. 版本与来源

- 工具版本：0.1.2；实测 QQNT：9.9.38-55723。
- 上游提交与许可证：见 [NOTICE.md](NOTICE.md) 与 [vendor/UPSTREAM.md](vendor/UPSTREAM.md)。
- 机器可读元数据：ai/manifest.json；单文件全文：llms-full.txt。
