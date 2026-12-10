# Agent Skills Hub

> 精选 AI Agent 技能的汇总仓库：**只收真正能用的，不收凑数的**。
> 每日 12:00 自动从上游顶级技能库同步，持续去劣存优。

[![Skills](https://img.shields.io/badge/skills-40-blue)](CATALOG.md)
[![Updated](https://img.shields.io/badge/updated-2026-12-10%2012:07-green)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

---

## 分类总览

| 分类 | 数量 | 覆盖范围 |
| --- | --- | --- |
| [编程工程](skills/programming/) | 12 | 调试、TDD、计划拆解、代码评审、语言工程规范 |
| [写作与内容](skills/writing/) | 5 | 技术文档、公告文案、去 AI 腔、ADR、变更日志 |
| [绘图与视觉](skills/design/) | 8 | 海报/视觉稿、算法艺术、配色主题、前端界面、设计系统 |
| [流程图与架构图](skills/diagrams/) | 6 | 流程图、时序图、ER 图、C4 架构图、思维导图（本仓库原创） |
| [文档办公](skills/documents/) | 4 | Word / Excel / PPT / PDF 的生成与编辑 |
| [元技能](skills/meta/) | 5 | 写 Skill、建 MCP Server、端到端测试、需求发散 |

> 完整清单见 [CATALOG.md](CATALOG.md)，每日变更见 [CHANGELOG.md](CHANGELOG.md)。

---

## 目录结构

```
skills/
  programming/   编程工程：调试、TDD、计划、评审、语言规范
  writing/       写作：协同写作、内部文案、去 AI 腔、ADR
  design/        视觉：海报、算法艺术、配色、前端界面、设计系统
  diagrams/      图表：流程图、时序图、ER 图、C4、思维导图
  documents/     办公：docx / xlsx / pptx / pdf
  meta/          元技能：写 Skill、建 MCP、端到端测试
sources/         上游来源清单与同步清单
scripts/sync.py  每日同步脚本
```

## 同步机制

- **上游来源**（见 [sources/upstreams.json](sources/upstreams.json)）：

| 仓库 | 说明 | 许可 |
| --- | --- | --- |
| [anthropics/skills](https://github.com/anthropics/skills) | Anthropic 官方技能库 | Apache-2.0 |
| [obra/superpowers](https://github.com/obra/superpowers) | 高质量工程流程技能集 | MIT |
| [wshobson/agents](https://github.com/wshobson/agents) | 覆盖面最广的插件/技能集 | MIT |

- **筛选标准**：有明确触发场景、内容自洽可独立使用、上游仍在维护。宁可少收，不收水文。
- **更新节奏**：每日 12:00 自动执行 `scripts/sync.py`，比对上游内容，有变更才提交。
- **手动同步**：

```bash
python scripts/sync.py           # 同步并重建索引
python scripts/sync.py --check   # 只检查是否有更新
```

## 使用方式

任一技能目录即一个可独立使用的 skill：把该目录放入你的 Agent skills 目录，或直接读取其中的 `SKILL.md` 作为指令。

每个技能目录下的 `SOURCE.md` 记录原始出处、提交哈希与许可证，转载内容版权归原作者所有。

## 统计

- 技能总数：**40**
- 上游同步：34 个　│　本仓库原创：6 个
- 最近同步：2026-12-10 12:07

## 许可

本仓库原创内容（`skills/diagrams/`、脚本、索引）以 MIT 发布；转载技能遵循其原始许可，详见 [NOTICE.md](NOTICE.md)。
