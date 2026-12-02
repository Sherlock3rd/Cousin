# 虚构示例

`case.json` 使用虚构 DemoQuest/DemoReward，演示新增任务、修改奖励、删除不再使用的任务。`tools/demo.py` 仅在内存中模拟写入，并在 output 生成：

- validation.json：类型、引用、范围、旧值及负向防护检查结果。
- review.json / review.html：包含目标与基线的 Review，复用原有深色左右对比展示。
- simulated-approval.json：明确标记 simulated，不是真实用户确认。
- simulated-apply.json / readback.json：模拟执行与回读。
- changelog.md：程序从模拟结果生成的旧值/新值日志。

运行：在包根目录执行 `py -3 tools/demo.py`。仅依赖 Python 3.10+ 标准库；不安装依赖，不读取凭据，不发网络请求。

示例采用规范化中间格式，不是 GDData 原生请求，不能直接传给现有 GDData 写入工具。演示校验器只覆盖本例的整数字段与单表奖励引用，不具备通用 Schema、嵌套结构、图、事务或线上版本锁能力。真实适配器需按接入指南补齐。
