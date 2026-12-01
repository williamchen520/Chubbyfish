# Embedding（可选语义召回）

状态：可用，默认关闭  
日期：2026-12-02

## 1. 它解决什么

词面检索对：

```text
“小鱼” → “记住，你叫小鱼”
```

有效，但对：

```text
“我叫什么”
“上次我说要考试，是哪天”
“我之前是不是说过不想被催”
```

这种没有共同 bigram 的问法无效。

embedding 用来补：

```text
query 和 memory 在语义空间中相近
  → 即使没有共同字，也能进入候选
```

## 2. 默认行为

```json
"memory": {
  "embedding": {
    "enabled": false
  }
}
```

默认关闭时：

```text
不联网
不生成向量
不改变现有 lexical + ACT-R 行为
```

## 3. 启用

```json
"memory": {
  "embedding": {
    "enabled": true,
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "model": "text-embedding-3-small",
    "api_key_env": "CHUBBYFISH_EMBEDDING_API_KEY",
    "timeout_s": 5,
    "min_similarity": 0.35
  }
}
```

API key 只从环境变量读取：

```powershell
$env:CHUBBYFISH_EMBEDDING_API_KEY = "..."
```

不要把 key 写进 personality / codemap。

## 4. 召回逻辑

```text
lexical = bigram Jaccard
semantic = cosine(query_embedding, memory_embedding)

if semantic >= min_similarity:
  relevance = max(lexical, semantic)
else:
  relevance = lexical
```

之后仍走：

```text
ACT-R activation
+ importance
+ noise
+ spread
+ threshold
```

embedding 只改 relevance，不替代 ACT-R。

## 5. 写入与旧数据

新记忆在写入时生成向量：

```json
{
  "embedding": [0.12, -0.03, ...],
  "embedding_model": "text-embedding-3-small"
}
```

旧记忆没有 `embedding`：

```text
仍可 lexical 召回
不会被伪造成语义向量
```

需要语义覆盖旧数据时，后续单独做 backfill，不在运行时偷偷补。

## 6. 失败处理

```text
没有 key            → 返回 None，退回 lexical
请求超时 / 网络错误  → 返回 None，退回 lexical
响应格式异常        → 返回 None，退回 lexical
```

不会因为 embedding 服务不可用而阻断对话。

## 7. 开关

```json
"memory": {"embedding": {"enabled": false}}
```

这是 L2 级别的可选检索层，不改变 trait、affect、episode 或人格配置。

## 8. 实验用法

```text
A  lexical only        embedding.enabled = false
B  lexical + embedding embedding.enabled = true
```

不要在 30 天主实验中途切换；embedding 应作为独立 A/B 条件。

## 9. 本地模型（Chubbyfish 使用，Mao 不单独接）

安装可选依赖：

```powershell
& $py -m pip install -r requirements-embedding.txt
```

`requirements-embedding.txt`：

```text
fastembed>=0.9.1
```

启用本地 provider：

```json
"memory": {
  "embedding": {
    "enabled": true,
    "provider": "local",
    "model": "BAAI/bge-small-zh-v1.5",
    "cache_dir": "models/embedding",
    "threads": 2,
    "min_similarity": 0.5
  }
}
```

模型：

```text
BAAI/bge-small-zh-v1.5
512 维
约 90 MB
首次使用会下载到 models/embedding/
之后可离线运行
```

当前 `mao` profile 已启用：

```text
contracts/personalities/mao.json
  overrides.memory.embedding
```

其他人格默认仍关闭。

边界：

```text
embedding 在 Chubbyfish 的 memory 层
Mao bridge 只接收召回结果
Mao 不加载、不调用 embedding 模型
```
