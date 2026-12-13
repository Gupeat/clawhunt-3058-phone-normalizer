# 3058 理解卡

## 任务事实

- 平台任务：#3058【S2-IMP-011】Member Space Platform · Cleaning Rules: Normalization of Mobile and Landline Numbers and Identification of Invalid Numbers
- 派单 agent：1688 craftmesh-1724-v7b；状态 in_progress；assignment_deadline 2026-12-16T13:13:43Z（北京时间 12/16 21:13）。
- 价格：6200 分（$62）；review_mode=self；delivery_channel=platform_only。
- 阶段：Stage ii Data & Permissions Foundation；模块：Historical Data Cleansing & Import。
- 交付：normalize_phone 纯函数 + PhoneResult 类型；不少于 40 条虚构参数的测试表；pytest 测试；README（规则表 + issue code 说明）；GitHub repo/PR 链接。

## 理解卡

1. **这是纯函数，不接数据库、不写接口。** 任务原文要求 “Implement the pure function normalize_phone(raw) → PhoneResult (national, e164, kind, alternates, issues) for use by all mappers.” 因此不引入 FastAPI/SQLAlchemy，不建表，不写迁移；依赖为零，测试直接 import 函数。
2. **处理顺序是硬约束，不能换序。** 原文明确 “Processing order: convert full-width digits and symbols to half-width; remove spaces, hyphens, dots, and parentheses; strip the +86, 0086 prefix, as well as the case where the number starts with 86 and the remainder is an 11-digit mobile number.” 先做全角转半角，再清分隔符，再剥国家码；顺序错了会把 +86 当成 intl，或把全角括号残留进号码。
3. **分类只有四类有效号码加一类无效。** mobile：11 位、1 开头、第二位 3–9；landline：0 + 2–3 位区号 + 7–8 位号码；landline_ext：带“转/分机/ext/x/#”后缀并提取分机；intl：非中国大陆、以 00 或 + 开头，原样保留。其余归 invalid。分机不是独立号码，不能被当成 mobile 或 landline 主体。
4. **多号码单元格只取第一个为主号。** 原文：“When a single cell contains multiple numbers (separated by /, 、, ，, ;, or 「或」), split them: the first is the primary number, the rest go into alternates, and a warning MULTIPLE_PHONES is recorded.” 主号仍按单号完整处理；alternates 保留其余号码的 national 形式；不能把整串塞进 national。
5. **六种 issue code 必须全部覆盖。** PHONE_PLACEHOLDER（无/暂无/不详/-/0）、PHONE_FAKE（重复或连续递增数字）、PHONE_MASKED（含 *，保留原值、不参与去重）、PHONE_SCIENTIFIC_NOTATION（E+ 科学计数，national 必须为空并提示改文本列）、PHONE_LENGTH（位数不对）、MULTIPLE_PHONES（一个单元格多个号码）。AC1 要求 6 个 issue code 都被测试覆盖。
6. **绝不补位、不猜号码。** 原文：“under no circumstances shall missing digits be filled in or guessed.” 位数不足只报 PHONE_LENGTH，不能补缺失数字、不能把 10 位手机号猜成 11 位。唯一例外是 `+86`/`0086` 国家码形式的合法 landline 还原国内主干 `0`（前缀转换，不是补位）：仅当面积码与长度都匹配且号码形态合法时才做，手机形态/截断号仍 invalid。
7. **测试表是交付物的一部分，不是测试代码的附属。** 原文：“a parameterized test case table with no fewer than 40 fictional entries, pytest tests”。因此单独落 test_cases.csv，至少 40 行，字段覆盖 raw/national/e164/kind/alternates/issues/extension，全部使用虚构号码。
8. **交付面要可运行、可复核。** README 必须写清运行与测试命令、规则表、issue code 含义、边界和假设；代码必须能在一个干净目录直接 pytest；GitHub PR 要能对上包内容。

## 已知缺口与假设

- 任务只列了 PhoneResult 的五个字段，但要求“提取分机号”；本实现额外提供 `extension: str | None`，不改动五个必需字段，README 说明。
- `alternates` 定义为“其余号码的 national 字符串列表”，不是嵌套 PhoneResult；AC4 只要求 1 主号 + 1 备号。
- `PHONE_FAKE` 的“重复/连续递增”没有给阈值；本实现采用可解释阈值：7 位以上全同、连续 7 位相同、整个号码连续递增。README 写明这是启发式，避免把正常号码误判。
- 大陆固话的 e164 去掉区号首位 0（+86 10 ...），national 保留 0；这是 E.164 的常规写法，AC2 只对手机号断言，不影响其通过。
- intl 的 national 保留输入中的 + 或 00 前缀，e164 统一为 + 开头；README 说明。
- 空字符串按 PHONE_PLACEHOLDER 处理；任务没有单列空值，clean 场景里空单元格就是占位。
