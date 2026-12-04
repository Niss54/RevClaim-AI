const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const ts = require("typescript");
const Module = require("node:module");

function loadTs(path, imports) {
  const mod = new Module(path);
  mod.require = name => {
    assert.ok(name in imports, "unexpected dependency " + name);
    return imports[name];
  };
  const source = ts.transpileModule(fs.readFileSync(path, "utf8"), {
    compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, esModuleInterop: true}
  });
  mod._compile(source.outputText, path);
  return mod.exports;
}
const helper = loadTs("frontend/lib/invoice-action.ts", {"./voice-client": {
  backendBaseUrl: () => "https://ledger.example", normalizeVoiceLanguage: () => "en-IN"
}});
for (const action of ["call","notify","checkout"]) {
  test(action + " requires operator identity and forwards only authorized inputs", async t => {
    const {POST} = loadTs("frontend/app/api/" + action + "/route.ts", {"@/lib/invoice-action": helper});
    const upstream = t.mock.method(global, "fetch", async () => Response.json({success:true}, {status:202}));
    const req = (body, auth) => new Request("https://local.example", {method:"POST",
      headers:auth ? {Authorization:"Bearer test"} : {}, body:JSON.stringify(body)});
    assert.equal((await POST(req({},false))).status,401);
    assert.equal((await POST(req({invoiceId:"i"},true))).status,400);
    if (action === "notify") assert.equal((await POST(req({invoiceId:"i",channel:"sms"},true))).status,422);
    assert.equal(upstream.mock.callCount(),0);
    assert.equal((await POST(req({invoiceId:"i",requestId:"r",email:"untrusted",amount:1},true))).status,202);
    const [url, options] = upstream.mock.calls[0].arguments;
    assert.equal(url,"https://ledger.example/v1/voice/invoices/i/actions/" + action);
    assert.deepEqual(JSON.parse(options.body),{request_id:"r",language_mode:"en-IN",discount_bps:0});
    assert.equal(options.headers.Authorization,"Bearer test");
  });
}

test("razorpay webhook verifies signature, requires tenant_id/invoice_id notes, and forwards payment identity", async t => {
  const crypto = require("node:crypto");
  const secret = "whsec_test_123";
  process.env.RAZORPAY_WEBHOOK_SECRET = secret;
  process.env.VOICE_INTERNAL_API_KEY = "internal_secret";
  const razorpayLib = loadTs("frontend/lib/razorpay.ts", { crypto });
  const { POST } = loadTs("frontend/app/api/webhook/razorpay/route.ts", {
    "next/server": { NextResponse: { json: (data, init) => Response.json(data, init) }, NextRequest: Request },
    "@/lib/razorpay": razorpayLib,
    "@/lib/voice-client": { backendBaseUrl: () => "https://ledger.example" },
  });

  const sign = body => crypto.createHmac("sha256", secret).update(body).digest("hex");

  // 1. Invalid signature -> 401
  const badRes = await POST(new Request("https://local.example", {
    method: "POST",
    headers: { "x-razorpay-signature": "invalid" },
    body: "{}",
  }));
  assert.equal(badRes.status, 401);

  // 2. Valid signature, missing notes -> 422
  const missingNotesBody = JSON.stringify({
    event: "payment.captured",
    payload: { payment: { entity: { id: "pay_1", amount: 50000, currency: "INR", notes: {} } } },
  });
  const missingRes = await POST(new Request("https://local.example", {
    method: "POST",
    headers: { "x-razorpay-signature": sign(missingNotesBody) },
    body: missingNotesBody,
  }));
  assert.equal(missingRes.status, 422);

  // 3. Valid signature + notes in payment_link while payment.notes is {} -> forwards cleanly
  const upstream = t.mock.method(global, "fetch", async () => Response.json({ reconciled: true, duplicate: false }, { status: 200 }));
  const okBody = JSON.stringify({
    event: "payment_link.paid",
    payload: {
      payment: { entity: { id: "pay_99", amount: 50000, currency: "INR", notes: {} } },
      payment_link: { entity: { id: "plink_99", amount_paid: 50000, currency: "INR", notes: { tenant_id: "t1", invoice_id: "inv1" } } },
    },
  });
  const okRes = await POST(new Request("https://local.example", {
    method: "POST",
    headers: { "x-razorpay-signature": sign(okBody), "x-razorpay-event-id": "evt_99" },
    body: okBody,
  }));
  assert.equal(okRes.status, 200);
  const [url, options] = upstream.mock.calls[0].arguments;
  assert.equal(url, "https://ledger.example/v1/voice/webhooks/razorpay");
  assert.equal(options.headers["X-Voice-Internal-Key"], "internal_secret");
  assert.equal(options.headers["X-Voice-Tenant-Id"], "t1");
  assert.deepEqual(JSON.parse(options.body), {
    provider_event_id: "evt_99",
    tenant_id: "t1",
    invoice_id: "inv1",
    amount_minor: 50000,
    currency: "INR",
    event_type: "payment_link.paid",
    provider_reference: "pay_99",
    payment_link_id: "plink_99",
  });
});

test("health route returns 200 liveness and capability status", async t => {
  t.mock.method(globalThis, "fetch", async () => new Response(null, {status:503}));
  const { GET } = loadTs("frontend/app/api/health/route.ts", {
    "next/server": { NextResponse: { json: (data, init) => Response.json(data, init) }, NextRequest: Request },
  });
  const live = await GET({ nextUrl: new URL("https://local.example/api/health") });
  assert.equal(live.status, 200);
  const liveBody = await live.json();
  assert.equal(liveBody.status, "ok");

  const ready = await GET({ nextUrl: new URL("https://local.example/api/health?ready=1") });
  assert.equal(ready.status, 503);
  const readyBody = await ready.json();
  assert.equal(typeof readyBody.capabilities.razorpayWebhookConfigured, "boolean");
});
