import assert from "node:assert/strict";
import { test } from "node:test";
import { executeIfAllowed } from "./tradeGate.js";

test("only finite positive numeric orders reach the seal and executor", async () => {
  const invalid = [undefined, null, true, false, "1", "1e2", "", [], [1], {},
    0, -0, -1, NaN, Infinity, -Infinity];
  const valid = [1, 0.01, 2.5e3, Number.MIN_VALUE, Number.MAX_VALUE];
  for (const amountUsd of [...invalid, ...valid]) {
    const order = { venue: "test", symbol: "XYZ", side: "buy" };
    if (amountUsd !== undefined) order.amountUsd = amountUsd;
    const posted = [];
    const executed = [];
    const fetchImpl = async (_, request) => {
      posted.push(JSON.parse(request.body).amountUsd);
      return { ok: true, json: async () => ({ ok: true, admission: "admitted" }) };
    };
    const result = await executeIfAllowed(order, o => executed.push(o.amountUsd), { fetchImpl });
    const expected = valid.includes(amountUsd) ? [amountUsd] : [];
    assert.deepEqual(posted, expected);
    assert.deepEqual(executed, expected);
    assert.equal(result.executed, expected.length === 1);
  }
});
