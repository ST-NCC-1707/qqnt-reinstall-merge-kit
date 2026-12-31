# 操作手册（Runbook）

> 本手册整理自 2026-12-31 的真实案例，但只有 qqmerge 的合成测试会被自动执行；真实密钥提取、解密导入和 QQ 版本差异需要使用者自行判断。所有命令中的日期、路径、账号都是占位示例，请替换为你自己的。

## 0. 准备与备份

1. 完全退出 QQ（托盘右键退出，确认任务管理器没有 QQ.exe / QQEX.exe）。
2. 备份两份原始数据：
   - 当前新环境的整个账号目录，至少复制 nt_db；
   - 重装前旧账号目录或旧备份（本工具只读它）。
3. 不要在 QQ 运行时操作 nt_db。演示中的路径别照抄，替换成你的账号目录。

## 1. 提取数据库密钥（需要登录，高风险步骤）

需要两把密钥：旧备份一把、新环境一把（可能不同）。**密钥可以由人类或 AI 智能体按步骤手动获取**；但账号登录（密码、扫码、二次验证）必须由账号所有者本人在 QQ 窗口完成，AI 不得索要或代填密码。

1. 确认 QQ 已完全退出。
2. 运行随仓库固定的修改版脚本，并把输出留在本机安全位置（不要放进仓库）：
   ~~~powershell
   pwsh -File .\vendor\qq-win-db-key\windows_ntqq_get_key.ps1
   ~~~
3. 脚本会以调试方式启动 QQ。**按提示由账号所有者本人在 QQ 窗口登录要处理的账号**；AI 可以操作本机终端和收集候选密钥，但不能代填密码、扫码或二次验证。
4. 登录后，脚本会输出多行 CAPTURED_KEY: ...。启动阶段和登录后的候选密钥可能不同；账号数据库通常使用登录后出现的那把。脚本不会自动退出，关闭 QQ 或结束脚本后汇总最后值。
5. 用后续导出步骤验证哪把密钥能解开 nt_msg.db；解不开的候选（如启动阶段密钥）丢弃。
6. 如果脚本不工作或脚本损坏：改用上游 ntdb_unwrap 或 QQDecrypt 教程。不要把密钥写进聊天、Issue 或仓库。
7. vendor/qq-win-db-key 受非商用开源协议约束；不愿意使用时请只采用外部工具，不复制该目录内容。

## 2. 安装固定版本依赖并解密导出（明文副本）

~~~powershell
py -3.11 -m venv .venv-upstream
.\.venv-upstream\Scripts\python.exe -m pip install -r vendor\ntqq-data-merge\requirements-lock.txt
~~~

在仓库根目录运行随仓库固定的上游导出脚本，分别给旧库和新库命名（例如 old / new）：

~~~powershell
.\.venv-upstream\Scripts\python.exe vendor\ntqq-data-merge\export.py
~~~

它会交互式询问：设备名称、数据根目录（留空用文档目录下的 Tencent Files）、数据库密钥。旧备份若不是完整数据根，可把它放进一个只含纯数字账号子目录的临时根目录后再运行，或按上游说明调整。

把两次输出目录整理为 old_export/ 和 new_export/（内部都含 nt_db/）。导出时使用对应环境的密钥。

说明：上游 export.py 会对 nt_db 中所有它认识的 .db 解密；现场有少数非核心库（如 bc_09.db）解不开，导出脚本会继续并报告失败。关键库至少应有：nt_msg.db、files_in_chat.db、rich_media.db。

保存合并前基线：

~~~powershell
Copy-Item new_export\nt_db\nt_msg.db before_nt_msg.db
~~~

## 3. 合并 nt_msg.db

先预览（默认不写目标库）：

~~~powershell
python -m qqmerge merge --old old_export\nt_db\nt_msg.db --target new_export\nt_db\nt_msg.db --cutoff 2026-11-07
~~~

确认统计并已备份后执行：

~~~powershell
python -m qqmerge merge --old old_export\nt_db\nt_msg.db --target new_export\nt_db\nt_msg.db --cutoff 2026-11-07 --apply
~~~

- cutoff 是新阶段开始日期（本机时区 00:00）；旧源里 40050 <= 该时刻的行才会进入目标。你的实际分界日请按真实情况改。
- 工具会先做只读预检：表结构不兼容、旧私聊槽缺少 UID 映射会在写入前报错中止。
- 输出 JSON 里记录每张表候选、按已有随机数+时间去重、按主键已存在、实际插入、被唯一约束跳过的行数。 
- 如果不指定 --cutoff，会合并旧源全部记录；这可能把旧源晚于目标基线的行也带进来，仅在明确知道旧源范围时才这样用。

## 4. 合并 files_in_chat / rich_media（辅助，需要 vendored 依赖）

~~~powershell
.\.venv-upstream\Scripts\python.exe examples\merge_aux.py old_export new_export 2026-11-07
~~~

说明：这是现场用过的辅助脚本，调用 vendored 上游 merge 函数；会打印很多“下载的文件 old_export/rich_media/... 不存在，跳过”的提示，表示不搬媒体文件，不影响索引合并。该辅助脚本不在自动测试覆盖内，运行前确认路径和 cutoff。

## 5. 合并后、导入前的校验

~~~powershell
python -m qqmerge audit --merged new_export\nt_db\nt_msg.db --old old_export\nt_db\nt_msg.db --before before_nt_msg.db --cutoff 2026-11-07 --md-out audit.md --json-out audit.json
~~~

退出码 0 表示：完整性 ok、私聊槽无未映射、旧行无法解释遗漏为 0、截止后新消息守恒。若不满足会返回非零，请先排查，不要导入 QQ。

## 6. 写回当前 QQ（高风险：先确认 QQ 完全退出）

**不要导入合并后的 FTS 搜索库**。实测 QQ 9.9.38-55723 会拒绝不匹配的 FTS 库并新建空索引；搜索索引问题见 RISKS_AND_LIMITS.md。

1. 再次确认任务管理器中没有 QQ.exe/QQEX.exe。
2. 备份当前 nt_db 到仓库外的安全位置（本步骤也会在导入脚本里生成 .backup.db，但不要依赖它做唯一备份）。
3. 把当前 nt_db 里与 FTS 相关的文件移出（group_msg_fts*、buddy_msg_fts*、data_line_msg_fts*、discuss_msg_fts*、msg_fts*）。可先建一个仓库外的 old_fts 文件夹：
   ~~~powershell
   $db = "你的路径\nt_qq\nt_db"
   $bak = "你的路径\old_fts"
   New-Item -ItemType Directory -Force -Path $bak | Out-Null
   Get-ChildItem -LiteralPath $db -File | Where-Object { $_.Name -match "(^|_)fts" } | Move-Item -Destination $bak
   ~~~
4. 设置 QQNT_KEY 环境变量为**目标环境**的密钥（或让脚本交互式无回显输入），运行写回脚本：
   ~~~powershell
   $env:QQNT_KEY = "目标环境密钥（只在本会话中设置，不要写入脚本或仓库）"
   .\.venv-upstream\Scripts\python.exe examples\import_core.py "你的路径\nt_qq\nt_db" "new_export\nt_db"
   ~~~
   它只写回 nt_msg.db、files_in_chat.db、rich_media.db；使用 vendored util.encrypt，保留每个库原有前 1024 字节头并重加密。
5. 启动 QQ，登录目标账号。QQ 会自己创建新的 FTS 索引（内容只包含之后的新消息；旧消息搜索不到属于已知限制）。
6. 抽查：11-06 前旧私聊/群聊是否显示；11-07 后新消息是否仍在；图片/文件是否正常。
7. 若要再做离线校验：关闭 QQ，把新 nt_db 再次导出解密为 verify_export，然后重复第 5 步 audit（合并后状态可用 old 与 before 参照）。

## 7. 回滚

保留好导入前 nt_qq/nt_db 的完整复制。需要回滚时：完全退出 QQ，移走当前 nt_db，把备份复制回 nt_db 原路径，再启动 QQ。不要在 QQ 运行时替换。

## 8. 遇到不一致时

- 校验非零退出：不要继续导入；把 audit.json/Markdown 和脱敏后的错误信息提 Issue（不要上传真实数据库、密钥或账号路径）。
- QQ 版本不是 9.9.38-55723：先备份，在副本上试；结构不匹配通常会以明确报错中止。
- 手机有更早消息：看 RISKS_AND_LIMITS.md 第 7 节；本手册不覆盖手机迁移。
