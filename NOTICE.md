# 上游来源与许可证声明（NOTICE）

本仓库明确区分“原创整理部分”和“上游打包部分”。上游快照固定在以下提交，运行时不依赖在线拉取；即使上游以后改名、改坏或删除，本仓库内仍保留已验证的版本。

## 1. vendor/ntqq-data-merge

- 来源：https://github.com/Zzzzzzyt/ntqq-data-merge
- 固定提交：e9c45f509d1a72b51b6f7bfc1ea170d99ddaf658
- 许可证：The Unlicense（公有领域），原文见 vendor/ntqq-data-merge/LICENSE
- 我们复制了仓库快照（不含 .git），**未改动其 Python 源码**；额外加入 requirements-lock.txt 锁定本仓库实测使用的依赖版本。
- 用途：export.py / ntqq_decrypt.py / util.py 等负责解密与重加密，util.py 的 DB_INFO 列出了合并所需的表键；merge.py 的辅助合并函数被 examples/merge_aux.py 复用。主 nt_msg 合并改用本仓库 qqmerge.merge（上游原版在大表上的 OR 去重会退化，我们不改上游文件）。
- 上游 README 已注明参考 QQDecrypt；其自身也包含 THIRD_PARTY_LICENSES/qq-dump-MIT.txt，随快照保留。

## 2. vendor/qq-win-db-key

- 来源：https://github.com/QQBackup/qq-win-db-key
- 固定提交：5c643c39bdc65a7ce3ecc414052fdfd93d5f9107
- 许可证：**非商用开源协议 第1版**，原文见 vendor/qq-win-db-key/LICENSE。该目录不属于本项目 MIT 授权范围，不得商用。
- 只打包了 Windows NTQQ 相关的 windows_ntqq_get_key 脚本、LICENSE、README 以及我们的修改版。
- **修改版声明（2026-12-31，由 AI 修改）**：
  - windows_ntqq_get_key.upstream.ps1 是上游原文副本；
  - windows_ntqq_get_key.ps1 是修改版，改动包括：修正 CONTEXT64 结构体大小、改用按 16 字节对齐的原始线程上下文、从 R9 读取真实 nKey 长度而不是硬编码 16 字符、记录多个候选密钥而不立即终止 QQ；
  - 逐行差异见 vendor/qq-win-db-key/our-changes.diff。
  - 修改原因：在 QQ 9.9.38-55723 上，原脚本会因线程上下文读取失败而取不到密钥，且启动阶段与登录后的数据库密钥长度/值可能不同。
- 密钥提取需要用户关闭并重新启动 QQ，并由账号所有者本人在 QQ 窗口登录（登录步骤不能交给 AI 代填密码/验证码）；密钥的提取与验证步骤可由人类或 AI 智能体按手册手动执行。本仓库不提供自动登录、不保存或上传任何密钥。

## 3. 仅引用、未打包的上游项目

- QQBackup/QQDecrypt：https://github.com/QQBackup/QQDecrypt —— 解密教程、风险说明与数据库解析文档。
- artiga033/ntdb_unwrap：https://github.com/artiga033/ntdb_unwrap —— 可选的 NTQQ 数据库密钥提取/解密工具。
- surelykidding/ntqq-data-merge：https://github.com/surelykidding/ntqq-data-merge —— 同主题的原始合并项目；Zzzzzzyt 分支的上游。
- The-Aries/qqnt-history-migration：https://github.com/The-Aries/qqnt-history-migration —— 实测迁移与局限记录。
- QQBackup/qq-win-db-key：见上，已打包部分文件。

## 4. 商标与关系

本项目与腾讯、QQ 官方无关联，未获其认可或赞助。QQ 名称仅用于说明兼容对象。使用本项目处理的数据应为使用者本人合法持有的本地数据；部分地区/场景的条款请自行确认。
