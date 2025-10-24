# 麻雀记导出为 Markdown（SparrowNoteExport）

将麻雀记（Sparrow）SQLite 数据库 `sparrow.db` 中的数据批量导出为 Markdown 文件，按类型分类存入 `./麻雀记/` 目录，并同时生成总览 JSON。

## 项目动机
- 麻雀记官方服务器域名已不可访问，图片/音频等多媒体无法导出，现仅导出文字类内容。
- 我的记录多在图文与清单中，且含有重要信息，遂借助 GPT 开发了此脚本以便自助迁移。

## 受启发
- 本项目受到 https://github.com/Topkill/SparrowNoteExport 的启发，感谢其项目支持。

## 导出范围说明
- 受限于多媒体存放在麻雀记服务器，目前仅导出：图文、清单、账号、日子、三省。
- 其他类型可参考数据库文件结构自行扩展。

## 法律与免责声明
- 仅用于个人数据迁移、学习与交流，不用于商业用途。
- 使用者应确保对数据拥有合法权利，由此产生的风险自行承担。
- 如权利方提出请求，将配合删除仓库或相关内容。

## 许可证
- 使用 MIT 许可证，详见 LICENSE。

## 支持一下
- 如果有帮助，请点个 Star。
- Star 趋势图：
  [![Star History Chart](https://api.star-history.com/svg?repos=OWNER/SparrowNote-data-export-markdown&type=Date)](https://star-history.com/#OWNER/SparrowNote-data-export-markdown&Date)

## 脚本
- 文件：`麻雀记转储md.py`
- 运行环境：Python 3.7+
- 依赖：
  - 必需：`html2text`, `beautifulsoup4`
  - Windows 可选：`pywin32`（用于尽量设置文件创建时间）

安装依赖：
```bash
pip install html2text beautifulsoup4  # Windows 如需设置创建时间：pip install pywin32
```

## 使用方法
1) 将 `sparrow.db` 放到脚本同目录。
2) 运行：
```bash
python3 麻雀记转储md.py
```
3) 导出结果位于 `./麻雀记/`，并生成 `./麻雀记/导出汇总.json`。

## 导出内容
- 图文（card.type = 0）：
  - 输出到 `./麻雀记/图文/`，正文由 HTML 转 Markdown；若标题为空，使用正文首行（最多 20 字）作为文件名基础。
  - 文件时间：优先用 `create_time/update_time`（自动识别秒/毫秒）。
- 清单（card.type = 11）：
  - 输出到 `./麻雀记/清单/`，标题来自 `CARD.TITLE`；清单项来自 `TO_DO_CARD.ITEMNAME`，利用 `TO_DO_CARD.RELATIVEID = CARD.ID` 关联。
- 账号（ACCOUNT_CARD）：输出到 `./麻雀记/账号/`，包含名称、账号、密码。
- 日子（DAY_CARD）：输出到 `./麻雀记/日子/`，日期由 `DAYDATE` 转换；文件时间也取 `DAYDATE`。
- 三省（QUESTION_CARD）：输出到 `./麻雀记/三省/`，包含问题与回答。

同时会生成 `导出汇总.json`，包含各类型条目的简要信息与导出文件路径。
