// Synthetic state only: these tests never start a browser or read local sessions.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const vm = require("node:vm");

const source = readFileSync(`${__dirname}/web/app.js`, "utf8");

function deferred() {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

function harness() {
  const body = deferred();
  const bodyRequested = deferred();
  const copies = [],
    downloads = [],
    requests = [];
  const nodes = new Map();
  const node = () => ({
    value: "",
    open: false,
    showModal() {
      this.open = true;
    },
    close() {
      this.open = false;
    },
    classList: { toggle() {}, add() {}, remove() {} },
    addEventListener() {},
    replaceChildren() {},
    append() {},
    remove() {},
    focus() {},
    select() {},
    click() {
      downloads.push(this.download);
    },
  });
  const sandbox = {
    URLSearchParams,
    location: { hash: "", pathname: "/" },
    history: { replaceState() {} },
    sessionStorage: { getItem: () => "synthetic-test-key", setItem() {} },
    document: {
      getElementById(id) {
        if (!nodes.has(id)) nodes.set(id, node());
        return nodes.get(id);
      },
      createElement: node,
      body: node(),
      addEventListener() {},
    },
    window: { addEventListener() {} },
    setInterval() {},
    setTimeout() {},
    URL: { createObjectURL: () => "blob:synthetic-test", revokeObjectURL() {} },
    navigator: {
      clipboard: {
        async writeText(text) {
          copies.push(text);
        },
      },
    },
    fetch: async (path, options) => {
      requests.push({ path, options });
      // Hold the unrelated initial list refresh; it cannot affect this export.
      if (path === "/api/threads") return new Promise(() => {});
      return {
        ok: true,
        json() {
          bodyRequested.resolve();
          return body.promise;
        },
        text() {
          bodyRequested.resolve();
          return body.promise;
        },
        blob() {
          bodyRequested.resolve();
          return body.promise;
        },
      };
    },
  };
  const context = vm.createContext(sandbox);
  vm.runInContext(source, context);
  vm.runInContext(
    'selected = "thread-a"; current = {id: "thread-a", title: "Synthetic example", messages: [{}]}; handoffPreview = {id: "thread-a", token: "synthetic-token", text: "Reviewed context", capabilities: {codex: true, t3: true}}; $("handoff-dialog").open = true;',
    context,
  );
  return {
    run: (code) => vm.runInContext(code, context),
    body,
    bodyRequested,
    copies,
    downloads,
    requests,
  };
}

test("handoff is not copied if the selection changes while its body loads", async () => {
  const h = harness();
  const exporting = h.run('continuePreview("copy")');
  await h.bodyRequested.promise;
  h.run('selected = "thread-b"; requestNumber += 1;');
  h.body.resolve({ text: "Synthetic handoff" });
  await exporting;
  assert.deepEqual(h.copies, []);
});

test("an invalidated thread cannot finish an in-flight handoff", async () => {
  const h = harness();
  const exporting = h.run('continuePreview("copy")');
  await h.bodyRequested.promise;
  h.run('invalidate("Thread was archived");');
  h.body.resolve({ text: "Synthetic handoff" });
  await exporting;
  assert.deepEqual(h.copies, []);
});

test("a download is cancelled if the selection changes while its body loads", async () => {
  const h = harness();
  const exporting = h.run('exportThread("markdown")');
  await h.bodyRequested.promise;
  h.run('selected = "thread-b"; requestNumber += 1;');
  h.body.resolve({});
  await exporting;
  assert.deepEqual(h.downloads, []);
});

test("an unchanged active selection can download a conversation", async () => {
  const h = harness();
  const exporting = h.run('exportThread("markdown")');
  await h.bodyRequested.promise;
  h.body.resolve({});
  await exporting;
  assert.deepEqual(h.downloads, ["Synthetic-example.md"]);
});

test("a closed preview cannot be revived by its delayed response", async () => {
  const h = harness();
  const opening = h.run("showHandoff()");
  await h.bodyRequested.promise;
  h.run("closePreview()");
  h.body.resolve({
    token: "late-token",
    text: "Late context",
    capabilities: { codex: true, t3: true },
  });
  await opening;
  assert.equal(h.run("handoffPreview"), null);
  assert.equal(h.run('$("handoff-dialog").open'), false);
});

test("copy sends the selected preview token and notes for server validation", async () => {
  const h = harness();
  h.run('$("handoff-notes").value = "Run tests first."');
  const copying = h.run('continuePreview("copy")');
  await h.bodyRequested.promise;
  const request = h.requests.find((r) => r.path.endsWith("/continue"));
  assert.equal(request.options.method, "POST");
  assert.deepEqual(JSON.parse(request.options.body), {
    token: "synthetic-token",
    destination: "copy",
    notes: "Run tests first.",
  });
  h.body.resolve({ text: "Validated reviewed context" });
  await copying;
  assert.deepEqual(h.copies, ["Validated reviewed context"]);
});
