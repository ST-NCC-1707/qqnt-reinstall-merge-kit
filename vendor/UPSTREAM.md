# vendor 说明

本目录把上游代码连同许可证、固定提交和必要补丁一起保存，避免上游以后修改或删除导致版本漂移。

| 目录 | 仓库 | 提交 | 许可证 | 改动 |
|---|---|---|---|---|
| ntqq-data-merge | Zzzzzzyt/ntqq-data-merge | e9c45f509d1a72b51b6f7bfc1ea170d99ddaf658 | Unlicense | 无源码改动；新增 requirements-lock.txt |
| qq-win-db-key | QQBackup/qq-win-db-key | 5c643c39bdc65a7ce3ecc414052fdfd93d5f9107 | 非商用开源协议 第1版（不可商用） | 只保留 Windows NTQQ 脚本；windows_ntqq_get_key.ps1 为 AI 修改版，diff 见 our-changes.diff |

- 上游 ntqq-data-merge 的依赖版本锁在 vendor/ntqq-data-merge/requirements-lock.txt（Python 3.11 / Windows x64 实测）。
- 不要直接删除这里面的 LICENSE 或上游 README。
- 修改 qq-win-db-key 脚本时，请继续保留文件头部的 MODIFIED COPY 声明与日期，并更新 our-changes.diff。
- 顶层 MIT 许可证不适用于 vendor/qq-win-db-key；详见根目录 NOTICE.md 和 AI_DISCLOSURE.md。
