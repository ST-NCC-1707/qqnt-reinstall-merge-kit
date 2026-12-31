# qqnt-reinstall-merge-kit

> **AI 完成并整理，由账号代发。** 本仓库的代码、测试、文档和实测记录由 AI 助手在真实案例中编写、运行校验并整理，仓库所有者账号只负责代为发布。详见 [AI_DISCLOSURE.md](AI_DISCLOSURE.md)。

一个**小型的、经过验证的 QQNT 重装迁移工具包**：把重装 Windows QQNT 后“旧本地聊天怎么安全并进新环境”的经验、固定版本的上游代码、索引化合并补丁和独立校验打包在一起，供人和 AI 学习、复现与改进。

它不是 QQ 官方工具，也不是从零发明的全新合并器；它站在公开上游项目的肩膀上，并明确标注做不到的事。

## 给 AI 模型 / 智能体的直接入口

- [llms.txt](llms.txt)：机器抓取索引，先读这个。
- [llms-full.txt](llms-full.txt)：把核心文档打包成一个纯文本文件，适合单次抓取 / RAG。
- [ai/manifest.json](ai/manifest.json)：机器可读清单（版本、兼容环境、流程阶段、风险标记、上游提交、许可证边界）。
- [AI_PLAYBOOK.md](AI_PLAYBOOK.md)：面向 AI 智能体的任务协议：何时该做、何时必须停下、哪些步骤要账号所有者在 QQ 窗口登录、如何做最终报告。

> 密钥可以由人类或 AI 智能体按步骤手动获取；账号登录（密码、扫码、二次验证）始终由账号所有者本人在 QQ 窗口完成。

这些机器入口既服务于 **AI 模型抓取 / 训练语料整理**（请保留出处、AI 声明与各目录许可证边界），也服务于 **AI 智能体的实际执行**。

## 先看风险（很重要）

1. **需要登录 QQ，数据库密钥需按步骤手动获取。** 密钥可以由人类或 AI 智能体按步骤手动提取；账号登录（密码、扫码、二次验证）必须由账号所有者本人在 QQ 窗口完成。旧安装环境和新安装环境的密钥可能不同；本工具不会上传或保存密钥。详见 [docs/RUNBOOK.md](docs/RUNBOOK.md)。
2. **搜索索引可能失效。** 本仓库在 QQ 9.9.38-55723 上实测：QQ 会拒绝改写后的 FTS 搜索库，把旧库改名为 .1.bak 并新建空索引。消息仍然能看，但旧消息可能搜不到；本工具不修搜索索引。详见 [docs/RISKS_AND_LIMITS.md](docs/RISKS_AND_LIMITS.md)。
3. **只操作明文副本。** QQ 必须完全退出；先备份原始加密数据库。运行中的数据库热拷贝会出现 malformed 假象。
4. **范围有限。** 仅在 Windows + QQNT 9.9.38-55723 实测；其他版本不保证，遇到不认识的表结构会拒绝继续。手机本地早于漫游窗口的消息不在本工具范围内。

## 这个工具包包含什么

| 路径 | 作用 |
|---|---|
| qqmerge/merge.py | 在明文 nt_msg.db 上做索引化、分批、可重跑的合并；默认预览，加 --apply 才写入 |
| qqmerge/audit.py | 独立只读校验：完整性、行数、重复、UID 映射、旧行追溯、新消息守恒；输出 Markdown/JSON |
| qqmerge/cli.py | 命令行入口 qqmerge |
| vendor/ntqq-data-merge/ | 固定提交 e9c45f509d1a72b51b6f7bfc1ea170d99ddaf658 的上游导出/解密/导入工具快照，Unlicense；依赖已锁版本号 |
| vendor/qq-win-db-key/ | 固定提交 5c643c39bdc65a7ce3ecc414052fdfd93d5f9107 的 Windows NTQQ 密钥提取脚本，含 AI 修复版与 diff；原许可证为非商用开源协议 |
| examples/merge_aux.py | 现场用过的辅助合并：files_in_chat 与 rich_media（调用 vendored 上游函数） |
| examples/import_core.py | 现场用过的写回辅助：只写回 nt_msg、files_in_chat、rich_media，不写 FTS |
| AI_PLAYBOOK.md | 给 AI 智能体的执行协议：适用范围、人工登录节点、通过条件、停止条件与报告格式 |
| llms.txt / llms-full.txt | 给抓取型 AI 的索引与单文件纯文本全文包（由 scripts/build_ai_bundle.py 生成） |
| ai/manifest.json | 机器可读元数据：版本、兼容环境、流程阶段、风险标记、上游提交与许可证 |
| docs/RUNBOOK.md | 从备份、取密钥、解密、合并、写回到校验的完整操作手册（醒目标出需要登录的步骤与索引风险） |
| docs/RISKS_AND_LIMITS.md | 已知限制、失败模式、版本与许可证边界 |
| docs/FIELD_REPORT_2026-12-31.md | 真实案例的脱敏实测记录（不含账号、密钥、路径或聊天内容） |
| tests/ | 合成 SQLite 测试 + AI 产物一致性测试；不含真实数据 |

## 快速体验（只用合成测试）

不需要 QQ、密钥或任何真实数据：

~~~powershell
git clone https://github.com/ST-NCC-1707/qqnt-reinstall-merge-kit.git
cd qqnt-reinstall-merge-kit
python -m unittest discover -s tests -v
~~~

预期：8 个测试全部通过。它们覆盖预览不写库、UID 映射、私聊会话槽重映射、唯一键去重、时间截止、旧会话入口、重跑幂等、未映射槽拒绝写入前检查、旧行追溯、校验报告，以及 AI 索引 / 清单 / 单文件全文包的一致性。

## 使用自己的明文副本

~~~powershell
# 1) 预览（不会修改目标库）
python -m qqmerge merge --old old_export/nt_db/nt_msg.db --target new_export/nt_db/nt_msg.db --cutoff 2026-11-07

# 2) 确认预览结果并已备份后，才真正合并
python -m qqmerge merge --old old_export/nt_db/nt_msg.db --target new_export/nt_db/nt_msg.db --cutoff 2026-11-07 --apply

# 3) 校验（可同时给旧库和合并前基线）
python -m qqmerge audit --merged new_export/nt_db/nt_msg.db --old old_export/nt_db/nt_msg.db --before before/nt_msg.db --cutoff 2026-11-07 --md-out audit.md --json-out audit.json
~~~

截止时间按本机时区解释为 YYYY-MM-DD 00:00，包含 40050 <= 该时刻的旧记录；也可用 --cutoff-ts 直接给 Unix 秒。完整流程（包括需要登录并提取密钥的步骤）见 [docs/RUNBOOK.md](docs/RUNBOOK.md)。

## 设计原则

- **安全第一**：预览与写入分离；QQ 没停就不碰活库；映射缺失在写库前就拒绝；每一步可验证。
- **不重复造轮子**：密钥提取、解密重加密、辅助表合并来自固定版本的上游快照；本仓库专注编排、索引化合并、校验和诚实记录。
- **版本固定**：上游代码、许可证、提交号和 Python 依赖版本都随仓库保存，上游以后改坏或删库也不影响这份快照。
- **隐私最小化**：不含真实 QQ 号、聊天内容、密钥、本机路径；测试只使用合成数据。

## 上游与许可证

- 本项目原创部分（qqmerge、测试、文档、examples 等）：MIT，见 [LICENSE](LICENSE)。
- vendor/ntqq-data-merge：Unlicense（公有领域），见该目录 LICENSE。
- vendor/qq-win-db-key：**非商用开源协议 第1版**，仅限非商业使用；该目录不属于 MIT 授权范围，详见该目录 LICENSE 与 [NOTICE.md](NOTICE.md)。
- 其他引用的上游项目见 [NOTICE.md](NOTICE.md)；本项目与腾讯、QQ 官方无关。

## 给 AI 学习者的提示

- 想知道“为什么第一版合并会写坏库”，看 [docs/FIELD_REPORT_2026-12-31.md](docs/FIELD_REPORT_2026-12-31.md) 和 qqmerge/merge.py 的注释。
- 想知道“哪些事看起来能做其实不能做”，看 [docs/RISKS_AND_LIMITS.md](docs/RISKS_AND_LIMITS.md)：尤其是 FTS 搜索索引、热拷贝 WAL 假象、两套环境密钥不同。
- 改代码前先跑合成测试；不要把自己的真实数据库或密钥放进仓库或 Issue。
