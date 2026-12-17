"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const {
    audit,
    readAudit,
    reconcileAudit,
    normalizeText,
    textHash,
    runQueueAudit
} = require("./chat-list.js");

test("normalizeText and textHash canonicalize whitespace and line endings", () => {
    assert.equal(normalizeText("  こんにちは\r\n  世界  "), "こんにちは\n 世界");
    assert.equal(textHash("テスト\r\n2行目"), textHash("  テスト\n2行目  "));
    assert.equal(textHash("   "), "");
});

test("audit appends JSONL entries and rotates safely above limit", () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "codex-audit-"));
    const logFile = path.join(tmp, "queue-audit.jsonl");
    try {
        assert.equal(audit({ event: "enqueue", threadId: "11111111-1111-4111-8111-111111111111", messageId: "m1", text: "続きをお願い" }, logFile), true);
        assert.equal(audit({ event: "defer", threadId: "11111111-1111-4111-8111-111111111111", messageId: "m1", reason: "canSend-false", text: "続きをお願い" }, logFile), true);
        const rows = readAudit(logFile);
        assert.equal(rows.length, 2);
        assert.equal(rows[0].event, "enqueue");
        assert.equal(rows[1].reason, "canSend-false");
        assert.equal(rows[0].textHash, textHash("続きをお願い"));
        assert.equal(rows[0].preview, "続きをお願い");
    } finally {
        fs.rmSync(tmp, { recursive: true, force: true });
    }
});

test("reconcileAudit excludes received prompts, preserves missing candidates, and tracks counts for duplicates", () => {
    const tid = "11111111-1111-4111-8111-111111111111";
    const records = [
        { at: "2026-12-18T03:05:00Z", event: "enqueue", threadId: tid, messageId: "m1", textHash: textHash("船2種の件"), preview: "船2種の件" },
        { at: "2026-12-18T03:05:10Z", event: "defer", threadId: tid, messageId: "m1", reason: "lock-busy" },
        { at: "2026-12-18T03:06:00Z", event: "enqueue", threadId: tid, messageId: "m2", textHash: textHash("なおってた"), preview: "なおってた" },
        { at: "2026-12-18T03:07:00Z", event: "enqueue", threadId: tid, messageId: "m3", textHash: textHash("月神ジャコモ案"), preview: "月神ジャコモ案" },
        { at: "2026-12-18T03:07:20Z", event: "recheck-exhausted", threadId: tid, messageId: "m3", reason: "canSend-false" },
        { at: "2026-12-18T03:08:00Z", event: "enqueue", threadId: tid, messageId: "m4", textHash: textHash("キャンセルした文"), preview: "キャンセルした文" },
        { at: "2026-12-18T03:08:05Z", event: "removed", threadId: tid, messageId: "m4", reason: "user-removed" },
        { at: "2026-12-18T03:09:00Z", event: "enqueue", threadId: tid, messageId: "m5", textHash: textHash("待機中"), preview: "待機中" },
        // Same prompt text sent twice: one received, one missing.
        { at: "2026-12-18T03:10:00Z", event: "enqueue", threadId: tid, messageId: "m6", textHash: textHash("同じ指示"), preview: "同じ指示" },
        { at: "2026-12-18T03:11:00Z", event: "enqueue", threadId: tid, messageId: "m7", textHash: textHash("同じ指示"), preview: "同じ指示" }
    ];
    const received = new Map([[tid, ["船2種の件\r\n", "同じ指示"]]]);
    const res = reconcileAudit(records, received, new Set(["m5"]));
    assert.deepEqual(res.received.map(x => x.messageId), ["m1", "m6"]);
    assert.deepEqual(res.queued.map(x => x.messageId), ["m5"]);
    assert.deepEqual(res.removed.map(x => x.messageId), ["m4"]);
    assert.deepEqual(res.missing.map(x => x.messageId), ["m2", "m3", "m7"]);
    assert.equal(res.missing[1].lastReason, "canSend-false");
});

test("runQueueAudit reconciles against thread/turns/list and copies without auto-sending", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "codex-audit-cmd-"));
    const logFile = path.join(tmp, "queue-audit.jsonl");
    const tid = "22222222-2222-4222-8222-222222222222";
    try {
        audit({ event: "enqueue", threadId: tid, messageId: "a1", text: "届いた文" }, logFile);
        audit({ event: "enqueue", threadId: tid, messageId: "a2", text: "未着の文" }, logFile);
        audit({ event: "recheck-exhausted", threadId: tid, messageId: "a2", reason: "active-writer" }, logFile);

        const calls = [];
        const copied = [];
        const opened = [];
        const infos = [];
        const server = {
            async request(method, params) {
                calls.push({ method, params });
                if (method === "thread/turns/list") {
                    return {
                        result: {
                            data: [{ items: [{ type: "userMessage", content: [{ type: "text", text: "届いた文" }] }] }],
                            nextCursor: null
                        }
                    };
                }
                throw new Error("unexpected rpc: " + method);
            }
        };
        const vscode = {
            env: { clipboard: { async writeText(t) { copied.push(t); } } },
            window: {
                async showQuickPick(items) { return items[0]; },
                async showInformationMessage(msg) { infos.push(msg); }
            }
        };
        const res = await runQueueAudit(vscode, server, async id => opened.push(id), logFile);
        assert.equal(res.received.length, 1);
        assert.equal(res.missing.length, 1);
        assert.equal(res.missing[0].preview, "未着の文");
        assert.equal(calls.every(c => c.method === "thread/turns/list"), true);
        assert.equal(copied.length, 1);
        assert.match(copied[0], /未着の文/);
        assert.match(copied[0], /active-writer/);
        assert.deepEqual(opened, [tid]);
        assert.equal(infos.length, 1);
    } finally {
        fs.rmSync(tmp, { recursive: true, force: true });
    }
});
