const {test} = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");

test("a failed preview still requires consent before any done request", async () => {
  const calls = [];
  const ctx = {window:{ConsoleWorkspace:{available:()=>true}}, document:{documentElement:{lang:"en"}},
    state:{items:[],byId:new Map()}, api:async path=>{calls.push(path); throw Error("offline");},
    h:(tag,attrs,...children)=>({tag,...attrs,children,remove(){},showModal(){this.oncancel();}})};
  ctx.document.body = {append(){}};
  vm.runInNewContext(fs.readFileSync("claude_discord/console/static/finish.js","utf8"),ctx);
  const result = await ctx.window.ConsoleFinish.completeMany(["t12","t13"]);
  assert.equal(result.cancelled,true);
  assert.equal(result.completed.length,0);
  assert.ok(calls.includes("/workspace/handoff"));
  assert.ok(!calls.some(path=>path.endsWith("/done")));
});

test("linked actions, goal and note appear before confirming a batch", async () => {
  const calls = [];
  let dialog;
  const row = {text:"🧑 Verify",path:"Test A",file:"status.md",line:4};
  const ctx = {window:{ConsoleWorkspace:{available:()=>true}}, document:{documentElement:{lang:"ja"}},
    state:{items:[],byId:new Map()}, api:async path=>{
      calls.push(path);
      if(path==="/goals") return {goals:[{id:"g123",title:"Launch",items:["t12"]}]};
      if(path==="/workspace/handoff") return {t12:{tasks:[row],open:1,earliest:"2030-01-01"}};
    },
    h:(tag,attrs,...children)=>({tag,...attrs,children,remove(){},showModal(){
      dialog=JSON.stringify(this);
      assert.equal(calls.length,2);
      this.children.at(-1).onclick();
    }})};
  ctx.document.body = {append(){}};
  vm.runInNewContext(fs.readFileSync("claude_discord/console/static/finish.js","utf8"),ctx);
  await ctx.window.ConsoleFinish.completeMany(["t12","t13"]);
  for(const text of ["本人 1件","日付なし 1件","2030-01-01","未確認","Launch","#page/goals-preview/p%3Ag123","#note/02_Contexts/Test%20A/status.md","未完了 1件"])
    assert.ok(dialog.includes(text),text);
  assert.deepEqual(calls.slice(2),["/items/t12/done","/items/t13/done"]);
});
