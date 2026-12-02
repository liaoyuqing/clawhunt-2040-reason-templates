# 会员空间平台 · 候选结构化推荐理由生成（工单 2040）

为一个入选候选生成 reasons[]：每条理由有 factor、text 与 evidence[]，evidence 的每一项都能指回本次匹配快照里的具体字段。文本全部由独立模板文件拼出，**不使用任何大模型**，因此同一次运行可复现、每句话可追溯。

## 目录结构

    app/
      config.py                环境变量读取（缺变量即报错，无默认值）
      db.py                    SQLAlchemy 2.0 引擎与 Session
      models.py                match_snapshot / match_factor / match_reason
      api/
        main.py                FastAPI 应用工厂
        schemas.py             请求与响应模型
        routes_reasons.py      POST /api/v1/match/reasons
      reasons/
        templates.py           理由模板（唯一文案来源）
        snapshot.py            快照读取（字段允许列表）
        planner.py             因子 → 模板变量映射
        plan.py                Reason / Evidence / ReasonPlan
        generator.py           阈值、排序、截断、渲染、二次校验
        safety.py              联系方式 / 员工备注 / 竞争关系三重拦截
        repository.py          快照与理由的持久化
    migrations/versions/0001_match_tables.py
    scripts/reverse_control.py 反向对照
    tests/                     96 条用例 + 10 个虚构快照 + 期望文本快照
    docs/checks/               机器可读证据日志

## 依赖与运行环境

- Python 3.11 及以上
- 依赖见 requirements.txt：fastapi、uvicorn、SQLAlchemy 2、alembic、psycopg（PostgreSQL 驱动）、pydantic 2、httpx、pytest
- 业务库为 PostgreSQL 16（本单不涉及向量检索，未启用 pgvector 扩展）；本单不涉及缓存，未接入 Redis

安装：

    python -m pip install -r requirements.txt

预期输出末行形如：Successfully installed alembic-1.14.0 fastapi-0.115.6 ...

## 环境变量

配置与密钥只从环境变量读取，仓库内没有任何连接串或口令：

- CLAWHUNT_DATABASE_URL：必填。SQLAlchemy 形式的数据库 URL，驱动为 psycopg 3（前缀 postgresql+psycopg）。主机、库名与口令由部署环境注入。未设置时程序启动即抛 ConfigError，不会退回任何默认库。

## 数据库迁移

    $env:CLAWHUNT_DATABASE_URL = "<部署环境给出的数据库 URL>"
    python -m alembic upgrade head

预期输出末行：INFO  [alembic.runtime.migration] Running upgrade  -> 0001_match_tables, create match tables

三张表都带平台统一审计列：id、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）。

该迁移已在 PostgreSQL 16.16 实例上跑过完整往返（downgrade base 再 upgrade head），日志见 docs/checks/pg16-migrate.log；同库内一次真实读写往返（写入快照 → 生成理由 → 落库 → 读回）见 docs/checks/pg16-roundtrip.log，脚本为 scripts/pg16_smoke.py。

## 启动接口

    python -m uvicorn app.api.main:app --port 8000

接口仅默认绑定回环地址；对外入口由部署时的反向代理提供。

- GET /healthz → {"status":"ok"}
- POST /api/v1/match/reasons，请求体二选一：
  - {"snapshot": {...}} 直接给快照
  - {"snapshot_id": "<uuid>", "persist": true} 从库里取快照并回写生成的理由
  响应：{"run_id": "...", "reasons": [{"factor","contribution","text","evidence":[...]}]}

## 运行测试

    python -m pytest -v

预期输出末行：96 passed, 1 warning in 1.60s（逐条用例输出见 docs/checks/pytest.log）

十次虚构案例的期望文本快照在 tests/fixtures/reason_snapshots.json，输入快照在 tests/fixtures/snapshots/case01..case10.json。

## 反向对照

    python scripts/reverse_control.py

预期输出末行：RESULT=PASS controls=3/3

三个对照分别把贡献分阈值从 5 改成 0、把排序改成升序、把三处联系方式拦截去掉，再复算同一条验收断言；三次都必须由 True 翻成 False，脚本才算通过。

## 验收条款对照

| AC | 落法 | 用例 |
| --- | --- | --- |
| 1 十个虚构案例与期望文本快照一致 | 10 个快照文件 + 逐字比对的期望文本文件 | test_reasons_match_the_expected_snapshot × 10 |
| 2 不出现联系方式字段 | 字段允许列表 + 变量级与整句级双重正则拦截 | test_evidence_field_paths_never_point_at_contact_fields 等 |
| 3 最多 4 条且按贡献分降序 | rank_factors 先筛后降序排序再截前 4 | test_six_qualifying_factors_yield_exactly_four_reasons 等 |
| 4 贡献分不足 5 不生成 | MIN_CONTRIBUTION = 5.0，按两位小数比较 | test_boundary_4_99_is_below_the_threshold 等 |

## 设计要点

1. 不使用大模型：generate_reasons 只做三件事——筛因子、排序截断、套模板。没有任何模型调用、没有随机数、没有网络请求，同一份快照两次运行的输出逐字节相同（test_regenerated_results_are_byte_identical）。
2. 取值只来自本次快照：快照读取器只映射允许列表里的键，contacts、staff_note、remark、relations 等键根本不会进入内存视图；这是联系方式与备注不外泄的第一道保证。
3. 三重过滤：变量级检查（值里含手机号/邮箱形态即整条理由丢弃）、整句级检查（渲染后再扫一遍）、evidence 字段路径检查（不许指向 phone、email、staff_note、competitor 之类）。
4. 竞争与冲突关系一律忽略：关系数据不进视图，渲染文本再扫竞争、竞品、冲突等词。
5. 写不出的因子宁可不写：区域不一致、赛道标签对不上、模板 key 不认识、引用下标越界时，该因子直接跳过，不做猜测。
6. 模板独立：文案只在 app/reasons/templates.py，改一个词所有相关理由同步变化，不需要改生成器。

## 对接点（本单依赖为无，接口桩已在仓库内）

- 上游推荐打分服务产出 match_snapshot：本仓库只读该快照，字段契约见 app/reasons/snapshot.py 的 MatchSnapshot.from_payload。
- 下游会员空间详情页读取 reasons[]：通过 POST /api/v1/match/reasons 或 repository.load_reasons 取用。
- 若上游暂未就绪，可直接用 tests/fixtures/snapshots 下的样例快照作为接口桩数据联调。

## 数据说明

仓库内全部数据为虚构测试数据，机构名、人名、标签、地域均为虚构类别或示例标签，不含任何真实个人信息或企业信息；交付物不出现客户名称。
