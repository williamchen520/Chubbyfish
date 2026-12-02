import assert from "node:assert/strict";
import test from "node:test";
import { createChubbyAnchor, lookRequest, textFeedback, userUtterance } from "./chubby-anchor.mjs";

test("sentiment: praise is positive, insult is negative, 不喜欢 is negative", () => {
  assert.ok(textFeedback("你真聪明，好棒") > 0);
  assert.ok(textFeedback("你太蠢了") < 0);
  assert.ok(textFeedback("我不喜欢被催") < 0);
});

test("sentiment: ordinary chat, long prompts and synthetic blocks are neutral", () => {
  assert.equal(textFeedback("今天天气不错"), 0);
  assert.equal(textFeedback("【你脑子里的记忆】你真聪明"), 0);
  assert.equal(textFeedback("很长" + "啊".repeat(200)), 0);
  assert.equal(textFeedback(""), 0);
});

test("anchor extracts the last user utterance from a rendered prompt", () => {
  const prompt = "【你脑子里的记忆】【刚才和主人聊过】主人：【你脑子里的记忆】【刚才和主人聊过】主人：你：是数据喂得不够，还是逻辑绕晕了…";
  assert.equal(userUtterance(prompt), "是数据喂得不够，还是逻辑绕晕了…");
  assert.equal(userUtterance("你好呀"), "你好呀");
  assert.equal(userUtterance("【只有提示词】"), "");
});

test("anchor sends session, personality and feedback, then returns the directive", async () => {
  const calls = [];
  const anchor = createChubbyAnchor({
    endpoint: "http://stub:1234/",
    personality: "chubby_warm",
    token: "secret",
    fetchImpl: async (url, options) => {
      calls.push({ url, body: JSON.parse(options.body), headers: options.headers });
      return { ok: true, json: async () => ({ chat_directive: "ANCHOR" }) };
    },
  });

  assert.equal(await anchor("main", "谢谢你，好棒"), "ANCHOR");
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "http://stub:1234/v1/decide");
  assert.equal(calls[0].headers.authorization, "Bearer secret");
  assert.equal(calls[0].body.session_id, "pet:main");
  assert.equal(calls[0].body.personality, "chubby_warm");
  assert.equal(calls[0].body.auto_feedback, true);
  assert.ok(calls[0].body.feedback.text > 0);
});

test("anchor falls back to directive and is fail-open", async () => {
  const fallback = createChubbyAnchor({
    fetchImpl: async () => ({ ok: true, json: async () => ({ directive: "OLD" }) }),
  });
  assert.equal(await fallback("main", "你好"), "OLD");

  const broken = createChubbyAnchor({
    fetchImpl: async () => {
      throw new Error("ECONNREFUSED");
    },
  });
  assert.equal(await broken("main", "你好"), "");

  const http500 = createChubbyAnchor({
    fetchImpl: async () => ({ ok: false, json: async () => ({}) }),
  });
  assert.equal(await http500("main", "你好"), "");
});

test("synthetic idle/task prompts become control text, not memory", () => {
  const idle = "【你脑子里的记忆】\n请从记忆或桌面上正在做的事里挑一个具体的话题，主动跟主人开口。";
  assert.equal(userUtterance(idle), "（安静了一会儿，主动找话题）");
  assert.equal(textFeedback(idle), 0);

  const task = "【任务完成】B站的结果已作为观察上下文提供。请用一句话向主人汇报。";
  assert.equal(userUtterance(task), "（任务完成）");

  const rendered = "【你脑子里的记忆】\n【刚才和主人聊过】\n主人：今天有点累";
  assert.equal(userUtterance(rendered), "今天有点累");
  assert.equal(userUtterance("今天有点累"), "今天有点累");
});

test("explicit screen request matches, capability question does not", () => {
  assert.equal(lookRequest("帮我看看屏幕上写了什么"), true);
  assert.equal(lookRequest("看一下当前窗口的文字"), true);
  assert.equal(lookRequest("你能看屏幕吗？"), false);
  assert.equal(lookRequest("今天有点累"), false);
});
