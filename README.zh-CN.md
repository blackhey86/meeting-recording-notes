# meeting-recording-notes

[English](README.md) | 简体中文

一个仅使用 Python 标准库的工具包、命令行程序和 Hermes 技能提示词，用于把完整会议逐字稿整理为有证据支撑的会议笔记，并可选支持访谈与课堂轻量模式。会议模式提供保留原文的切块、证据卡校验、确定性的引文/数字/状态检查、Markdown 质量门和独立语义复审校验；访谈和课堂模式改用引语账本、Markdown 与独立复审门禁，不走会议证据卡。

## 功能范围

包含：

- 解析 TXT、Markdown、SRT、WebVTT 和受支持的腾讯会议兼容 JSON，支持可选的 `speaker_heading_levels` 按 Markdown 标题识别说话人。
- 无损逐字稿规范化、可配置切块、overlap 来源标识和可续跑 manifest。
- 证据卡、清洗后证据、终稿 Markdown 和独立复审报告校验器。
- 可选访谈（`interview`）与课堂（`class`，支持 `transcript` 或 `provided_notes`）模式，提供程序化引语账本、Markdown 与复审门禁（`verify_quote_ledger`、`validate_light_markdown`、`validate_light_review`）。
- 严格的终稿命名与 frontmatter 门禁：frontmatter 仅允许规定键、拒绝重复键/残缺行/未知键，校验 frontmatter、一级标题、会议信息中的议题与文件名四处会议名称一致，并检查控制字符和文件系统安全文件名。
- 通用提示词和可编辑的笔记模板。
- 提示词内置 information-usability（信息可用性）写作规则（每句有完整意思、剔除碎片口径且防止误删实质内容）与待办“三问”收录标准（明确布置、可检验交付、责任方可认定）。
- 本地 CLI 与 Python API；核心运行时不依赖任何第三方包。

不包含：录制获取、ASR、LLM 推理、浏览器自动化、Office 文档提取、笔记库写入、凭证或登录态。这些能力由使用方按需接入外部适配器，详见 [docs/adapters.md](docs/adapters.md)。

## 环境要求与安装

需要 Python **3.10 或更高版本**。

```console
python -m pip install .
```

开发时如果暂不安装，POSIX 系统可在命令前加 `PYTHONPATH=src`；其他平台请配置等价的 `src` 导入路径。

## CLI

安装后的命令为 `meeting-notes`。以下示例全部使用虚构数据和相对路径。

### 准备逐字稿

```console
meeting-notes prepare examples/fictional.txt \
  --format txt --output-dir run \
  --min-chars 8000 --max-chars 12000 --overlap-segments 1
```

格式可选 `txt`、`md`、`srt`、`vtt` 和 `tencent_json`。命令读取 UTF-8，并在 `run/` 下写入 `transcript.normalized.json`、`chunks.json` 和 `manifest.json`。重复运行时可能覆盖这三个生成文件，但不会修改其他文件。Markdown 用标题标注说话人时，可加 `--speaker-heading-levels 2`（或 `2,3`），或在 Python 中调用 `parse_transcript(raw, "md", speaker_heading_levels=[2])`；不传参的默认行为完全不变。

规范化 JSON 的 `parsed` 字段保存解析结果，`source_sha256` 保存原始 UTF-8 输入字节的 SHA-256。

### 核验证据

```console
meeting-notes verify run/evidence.json run/transcript.normalized.json \
  --output run/programmatic-qa.json
```

省略 `--output` 时，JSON 结果输出到 stdout。结果包含 `notes` 和 `anomalies`；保留的证据会标记为 `verified`，无依据的条目或行动字段会被删除或清空，并记录异常。

### 校验候选 Markdown

```console
meeting-notes validate-markdown run/candidate.md \
  --transcript run/transcript.normalized.json \
  --metadata run/metadata.json --require-frontmatter
```

成功时输出 `[]` 并退出 `0`；存在校验问题时输出 JSON 列表并退出 `1`；输入错误向 stderr 输出简短信息并退出 `2`。

CLI 默认使用通用 profile，不限定必需标签或来源词汇。需要限制时可显式添加并重复使用以下选项：

```console
meeting-notes validate-markdown run/candidate.md --require-frontmatter \
  --required-tag meeting --required-tag project \
  --allowed-source "local transcript" --allowed-source "audio upload"
```

可选严格样式检查默认关闭（`strict_style=False`），默认行动项表格与 em dash 未知占位保持不变，仅在调用方明确需要时开启：

```console
meeting-notes validate-markdown run/candidate.md --strict-style
meeting-notes validate-markdown run/candidate.md --strict-style --allow-dash
```

`--strict-style` 检查正文破折号（`—`/`–`，可用 `--allow-dash` 豁免）、emoji、转写存疑占位标记（`transcript_doubt_marker`：`转写名称待确认`/`转写名称待核实`）、精确的二级“待确认事项”章节以及四级及以上标题。数字反查只遮蔽行首列表序号和标题序号，不影响正文数字检查。

### 校验独立复审报告

```console
meeting-notes validate-review run/independent-review.json \
  --candidate run/candidate.md --manifest run/manifest.json \
  --evidence-card run/evidence/chunk-0001.json \
  --evidence-card run/evidence/chunk-0002.json \
  --anomalies run/anomaly-ledger.json --reviewer-id reviewer-c \
  --forbidden-reviewer extractor-a --forbidden-reviewer writer-b
```

命令输出 JSON 问题列表。只要存在问题，或报告为 `pass=false`，即使报告结构有效也退出 `1`。只有零问题且 `pass=true` 才成功。

## Python API

```python
from meeting_recording_notes import (
    chunk_segments,
    create_manifest,
    parse_transcript,
    validate_markdown,
    verify_notes,
)

raw = "Speaker A: Approve the fictional pilot."
parsed = parse_transcript(raw, source_format="txt")
chunks = chunk_segments(parsed["segments"], min_chars=20, max_chars=100)
manifest = create_manifest(chunks)

result = verify_notes(evidence, parsed["segments"])
issues = validate_markdown(
    candidate,
    segments=parsed["segments"],
    metadata={"title": "Fictional Pilot Review"},
    require_frontmatter=True,
    required_tags=(),
    allowed_sources=None,
    file_name="2026-04-15 Fictional Pilot Review.md",
)
```

公共导出还包括续跑辅助函数、引文定位、证据卡校验和独立复审校验。为保持向后兼容，省略 `required_tags` 和 `allowed_sources` 时仍使用旧版 Python validation profile。通用集成应显式传入自己的 profile：`required_tags=()` 关闭必需标签限制，`allowed_sources=None` 关闭来源限制。

轻量访谈/课堂流程还导出 `verify_quote_ledger`、`validate_light_markdown`、`validate_light_review`、`create_light_run_dir` 和 `write_text_no_overwrite`（纯标准库，写入采用独占创建不覆盖已有文件），配合引语账本、绑定候选稿/账本/原文三类 SHA-256 的复审报告和 `candidate-vN.md` 版本留存使用。模式规则见包内 `src/meeting_recording_notes/resources/modes/`，复审提示词见 `light-review.md`（位于 `resources/prompts/`）。

## Hermes 技能入口

把仓库根目录的 [SKILL.md](SKILL.md) 作为 Hermes 技能提示词。它按交付物在会议（默认）、访谈和课堂三种模式间分流，并引用 `docs/` 以及 `src/meeting_recording_notes/resources/` 下的提示词、模板和模式文档；这些资源也会随安装包发布。会议流程为：证据卡 → 程序核验 → 综合成稿 → 独立语义复审；访谈和课堂使用上述轻量引语账本与复审门禁。

## 独立语义复审不可省略

确定性核验只检查结构、显式状态、文字引文、数字和部分元数据关系，不能证明摘要忠实、覆盖完整、归属正确或文字质量合格。独立语义复审必须对照完整逐字稿、全部证据、清洗后证据、候选稿、manifest 和异常历史。程序零问题不能替代独立语义复审。

## 隐私与输出边界

核心只在本地解析和校验，不发起网络请求。会议内容、说话人、引文和复审过程件可能包含敏感信息。请使用自行选择的存储位置，执行适当的保留策略，绝不在测试或 issue 中发布真实逐字稿或凭证。

CLI 只写入显式指定的输出路径，不传输内容、不访问账号、不选择个人笔记库，也不声称拥有任何本机授权。可选 ASR、会议服务、LLM、浏览器和笔记库适配器应分别定义自己的安全与隐私边界。详见 [PRIVACY.md](PRIVACY.md) 和 [SECURITY.md](SECURITY.md)。

## 测试

```console
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m py_compile src/meeting_recording_notes/*.py
```

安装后可直接运行 `python -m unittest discover -s tests -v`，无需再设置导入路径。测试和 fixtures 只使用虚构材料。

## 1.3.0 更新说明

- 按会议形态组织正文与观点聚合：研讨/课题类按课题方向或核心观点聚合模块（痛点、对应思路与条件在同一处一次讲完，不再拆成“需求一节、方案一节”重复展开）；多部门汇报例会按业务议题/工作流聚合而非按发言单位流水账（roll-call）排列；推进/协调类重点写透分歧与处理、方案与判据、影响。
- 观点先行起段与建议归并：每段首句先给归纳判断，同方向多条建议归并为方向观点加精炼支撑（不把个人提议包装成共识），同一观点全篇只讲一次，篇幅按信息密度决定、不设字数下限（minimum word count）。
- 去多重叠甲但保留或然语气：保留“可能/拟/建议”（may/possible/proposed）等限定词，去掉“有发言称”等溯源标签、重复的“尚未拍板/未形成定论”尾巴和“（仅代表个人意见）”式括号自我声明。复审规则明确：已归并建议省略细碎举例不算遗漏、不得逼写稿人加回标签叠甲，跨节重复、人头流水账与多重叠甲判为阻断项。
- 角色标签与可选严格门禁：当原始 speaker 标签坍缩为同一标签时，`unit_or_speaker` 与 `text` 归属可使用不带未确认姓氏的职能角色标签（原始 speaker 字段仍忠实保留）；可选 `strict_style=True` 新增正文转写存疑占位标记拦截 `transcript_doubt_marker`。公开默认 profile（`strict_style=False`、行动项 em dash 缺失值、标签与来源可配置）保持不变。

## 1.2.0 更新说明

- 多片段引文支持：`quote` 可用单个 `…` 拼接多个逐字片段，并在声明的 `segment_ids` 内按原文顺序定位；数字和待办负责人/期限/依赖只按实际命中片段所在段反查，多挂无关段不再提供豁免。
- 复审与元数据加固：新增可选 `expected_source_sha256` 来源哈希绑定；`forbidden_reviewer_ids` 类型强校验失败关闭（禁止字符串退化为单字集合）；metadata 数字/日期豁免收窄到基础字段、`date_resolution` 纯 ISO 日期与 `confirmed_value`；不可哈希异常字段改为报 schema 问题而非抛异常。
- 输入解析与 CLI 修复：支持 SRT BOM 与多块间多空行；非对话纯文本可选 `expect_speaker_labels=False`；显式拒绝未翻页腾讯 `more: true` 与纯空白 ID；CLI 在 JSON 读取入口拒绝非有限浮点溢出。
- 可读性与成稿/复审规则：成稿完整句子优先于过度压缩，禁止在正文插入溯源考证括号；扩展可选 `strict_style` 下的禁用标题前缀与中文序号连续性检查。公开默认 profile（`strict_style=False`、行动项 pipe 表格 em dash 缺失值、标签与来源可配置）保持不变。

## 设计参考

公开工作流参考，以及分离确定性质量门和语义质量门的理由，见 [docs/design-rationale.md](docs/design-rationale.md)。本项目没有复制上游项目代码。

## 许可证

MIT，详见 [LICENSE](LICENSE)。
