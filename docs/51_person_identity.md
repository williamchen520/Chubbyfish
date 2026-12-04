# Person Identity：把“人”和“事件”分开

日期：2026-12-03  
状态：P0–P5 已落地；P4 仅本地 API，Sensory 尚未自动映射

## 1. 为什么单独一层

人名不是普通事件记忆：

```text
认得脸 / 知道是谁 / 记得发生过什么
但名字一时取不出来
```

这是 TOT（tip-of-the-tongue），不是“这个人被删除”。

因此：

```text
person_identity  稳定的身份锚
episodic memory  会衰减的事件记忆
```

## 2. 数据结构

```json
{
  "version": 1,
  "person_id": "person:default",
  "canonical_name": "小鱼",
  "aliases": [],
  "relationship": "",
  "identifiers": {"face": [], "voice": []},
  "source": "stated",
  "confidence": 0.95,
  "name_confidence": 0.95,
  "last_confirmed_at": "2026-12-03T18:00:00+08:00",
  "consent": "explicit",
  "updated_at": "2026-12-03T18:00:00+08:00"
}
```

存储：

```text
SQLite person_identities
person_id PRIMARY KEY
schema 12
```

## 3. 名字检索状态

```text
known       confidence >= 0.80
uncertain   0.40–0.80
tip         0.15–0.40
unknown     < 0.15 或无名字
```

对应 prompt：

```text
known      用户叫 X
uncertain  可能是 X，但不够确定
tip        认得这个人，但名字一时想不起来
unknown    不要猜名字
```

## 4. 与 user_model 的关系

```text
user_model        说话对象、偏好、情绪立场
person_identity   稳定身份、名字、别名、关系、识别器
```

`user_model.person_id` 指向 `person_identity`。

`_resolve_person()` 在 decide 时：

```text
加载 person
→ 从 user_model.identity.name 同步
→ 保存 person
→ user_model.display_name 对齐
→ 注入 StepInput / prompt
```

## 5. 与 episodic memory 的关系

新记忆行可带：

```json
{"person_id": "person:default"}
```

旧行没有该字段，仍兼容。

P3 只做**关联字段**，还没有按 person 过滤召回；下一步才是：

```text
recall(session, query, person_id)
```

## 6. 当前边界

```text
P0 person 数据结构        完成
P1 user_model 对齐        完成
P2 TOT / 置信度提示       完成
P3 memory.person_id       完成

P4 face/voice 标识与解析  本地 API 已做
P5 按 person 过滤召回      已做（legacy 行仍兼容）
```

## 7. 不做什么

```text
不把名字放进普通 ACT-R 衰减
不在低置信度时猜名字
不把 user_id 直接当 person_id
不把脸/声音未经 consent 写进 person
```

## 8. P4/P5 补充

本地 API：

```http
GET  /v1/person?person_id=...
GET  /v1/person?face=...&voice=...
GET  /v1/person
POST /v1/person
```

`POST /v1/person` 可写：

```json
{
  "person_id": "person:x",
  "canonical_name": "阿微",
  "aliases": ["微"],
  "relationship": "朋友",
  "identifiers": {"face": ["face-x"], "voice": ["voice-x"]},
  "confidence": 0.9,
  "source": "stated"
}
```

召回过滤：

```text
recall(..., person_id="person:x")
```

规则：

```text
有 person_id 的记忆：必须匹配当前 person
没有 person_id 的旧记忆：仍兼容，不强制排除
```

也就是说，P5 先保证“已知人物不会被别人的记忆串进来”；
旧库完全收紧要等一次显式迁移。

Sensory 的 face/voice → person_id 自动映射仍未接；当前需要调用方显式传 identifier。
