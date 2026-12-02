# 跨项目游戏配表接入模板

版本：1.0 · 2026-12-02。面向游戏系统策划与配置执行助手。

将配置检查、配置流程、人员沟通和工具通信统一成一个模板；每个项目只填写自己的适配信息、业务约束和工具实现。本文档是工作模板，不是可直接连接任意服务的通用写入客户端。

## 从这里开始

1. 阅读 [通用规则](docs/01-rules.md)、[检查矩阵](docs/02-checks.md)、[完整流程](docs/03-workflow.md)、[通信规范](docs/04-communication.md)。
2. 按 [接入指南](docs/05-onboarding.md) 将 `templates/` 合并到目标项目，不覆盖已有规则；填写 `project-profile.json`。
3. 实现并验证项目适配器，补齐表关系、枚举、资源、版本及导出入口；没有能力的环节标记 blocked，不能当作通过。
4. 运行离线示例：`python3 tools/demo.py`（Windows 使用 `py -3 tools/demo.py`）。生成 `examples/output/review.html`、Review 清单、模拟回读和机器日志。
5. 在获准的测试项目完成一次真实小范围闭环，再按同样流程执行正式配表。

## 内容索引

| 内容 | 入口 |
|---|---|
| 所有项目共用的规则与授权边界 | [01-rules](docs/01-rules.md) |
| 字段、跨表、业务、运行检查 | [02-checks](docs/02-checks.md) |
| 从需求到验收的交付物和状态 | [03-workflow](docs/03-workflow.md) |
| 策划沟通、API、编辑器、失败处理 | [04-communication](docs/04-communication.md) |
| 新项目接入与能力验收 | [05-onboarding](docs/05-onboarding.md) |
| Dobe/GDData 适配参考及适用边界 | [Dobe 参考](adapters/dobe-reference.md) |
| 可复制的入口、配置档案、需求与审计模板 | [templates](templates/AGENTS.md) |
| 完全虚构的增改删案例 | [示例说明](examples/README.md) |
| 提炼来源及维护策略 | [来源清单](docs/06-sources.md) |

## 复用边界

通用层负责“怎么查、怎么审、怎么写、怎么证明”；项目层负责“去哪读写、字段什么意思、哪些引用和业务条件成立”。Dobe 表名、任务类型、资源名、文本键规则和数值不自动成为其他项目规则。

示例只做本地模拟，未连接 GDData、编辑器或游戏。离线通过不表示项目接入、导出、构建或实机通过。正式写入必须使用目标项目已经验证的适配器与确认流程。
