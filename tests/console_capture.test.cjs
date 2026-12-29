const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
function setup() {
  const source = fs.readFileSync('claude_discord/console/static/app.js','utf8');
  const begin = source.indexOf('// Capture submission is locked');
  const code = source.slice(begin, source.indexOf('// The capture box', begin));
  let release, calls = 0;
  const form = {setAttribute(k,v) {this[k]=v;},querySelectorAll:() => []};
  const elements = {'capture':form,'capture-input':{},'capture-status':{textContent:''},'capture-pin':{checked:false}};
  const bodies = [];
  const ctx = {window:{ConsolePaste:{ready:()=>[],clear:()=>{},prepareText:() => new Promise(r => {release=()=>r({text:'task',files:[]});})}},
    $:id=>elements[id],CAPTURE:'__capture__',autostart:()=>true,T:{capturing:'Adding…',paste_wait:'Uploading'},
    api:async(_path,opts)=>{calls++;bodies.push(opts.body);return {item:{id:'c1'}};},refresh:async()=>{},state:{view:'todo'},setView:()=>{},renderList:()=>{},revealSelection:()=>{},toast:()=>{}};
  vm.createContext(ctx); vm.runInContext(code,ctx);
  return {ctx,elements,bodies,calls:()=>calls,release:()=>release()};
}
test('capture blocks repeated submissions before upload and API response finish',async()=>{
  const f=setup();
  const first=f.ctx.capture('task');
  const second=f.ctx.capture('task');
  f.release();
  assert.equal(await second,false);
  assert.equal(await first,true);
  assert.equal(f.calls(),1);
});
test('capture immediately announces pending state and releases controls on completion',async()=>{
  const f=setup(); const promise=f.ctx.capture('task');
  assert.equal(f.elements.capture['aria-busy'],'true');
  assert.equal(f.elements['capture-input'].readOnly,true);
  assert.equal(f.elements['capture-status'].textContent,'Adding…');
  f.release(); await promise;
  assert.equal(f.elements.capture['aria-busy'],'false');
  assert.equal(f.elements['capture-input'].readOnly,false);
  assert.equal(f.elements['capture-status'].textContent,'');
});
test('upload error unlocks submission and retains attachments for a retry',async()=>{
  const f=setup(); let cleared=0;
  f.ctx.window.ConsolePaste.clear=()=>cleared++;
  f.ctx.window.ConsolePaste.prepareText=async()=>{throw new Error('upload failed');};
  assert.equal(await f.ctx.capture('task'),false);
  assert.equal(cleared,0);
  assert.equal(f.elements['capture-input'].readOnly,false);
  f.ctx.window.ConsolePaste.prepareText=async()=>({text:'task',files:[]});
  assert.equal(await f.ctx.capture('task'),true);
  assert.equal(f.calls(),1);
});
test('an accepted capture is not offered for retry when a subsequent render fails',async()=>{
  const f=setup();
  f.ctx.renderList=()=>{throw new Error('render failed');};
  const promise=f.ctx.capture('task'); f.release();
  assert.equal(await promise,true);
  assert.equal(f.calls(),1);
});
test('attachments still uploading do not submit or leave the form locked',async()=>{
  const f=setup(); f.ctx.window.ConsolePaste.ready=()=>null;
  assert.equal(await f.ctx.capture('task'),false);
  assert.equal(f.calls(),0);
  assert.equal(f.elements['capture-input'].readOnly,false);
});
test('a rejected request releases controls and keeps attachments',async()=>{
  const f=setup(); let cleared=0;
  f.ctx.window.ConsolePaste.clear=()=>cleared++;
  f.ctx.api=async()=>{throw new Error('503');};
  const promise=f.ctx.capture('task'); f.release();
  assert.equal(await promise,false);
  assert.equal(cleared,0);
  assert.equal(f.elements['capture-input'].readOnly,false);
});
test('a pinned capture is sent pinned and the pin is for that request only',async()=>{
  const f=setup(); f.elements['capture-pin'].checked=true;
  const promise=f.ctx.capture('task'); f.release();
  assert.equal(await promise,true);
  assert.equal(f.bodies[0].pinned,true);
  assert.equal(f.elements['capture-pin'].checked,false);
});
test('an unpinned capture does not send a pin',async()=>{
  const f=setup();
  const promise=f.ctx.capture('task'); f.release();
  assert.equal(await promise,true);
  assert.equal('pinned' in f.bodies[0],false);
});

function setupSocial(settings, lang='ja') {
  const f=setup();
  f.elements['capture-social']={checked:true};
  Object.assign(f.ctx,{LANG:lang,localStorage:{getItem:key=>settings[key] ?? null}});
  vm.runInContext(fs.readFileSync('claude_discord/console/static/social.js','utf8'),f.ctx);
  f.ctx.ConsoleSocial=f.ctx.window.ConsoleSocial;
  return f;
}

test('social posting needs a selected network and explicit confirmation for each capture',async()=>{
  const settings={}, f=setupSocial(settings,'en');
  let opened=false;
  f.ctx.window.ConsoleSocial.edit=()=>{opened=true;};
  assert.equal(await f.ctx.capture('task'),false);
  assert.equal(opened,true);
  settings.socialTargets='X,unknown,Threads';
  f.ctx.window.confirm=message=>{
    assert.match(message,/- X: Original\n- Threads: Original\n/);
    assert.doesNotMatch(message,/unknown/);
    assert.ok(message.endsWith('\n\ntask'));
    return false;
  };
  assert.equal(await f.ctx.capture('task'),false);
  assert.equal(f.calls(),0);
  assert.equal(f.elements['capture-social'].checked,true);
  f.ctx.window.confirm=()=>true;
  f.ctx.autostart=()=>false;
  const promise=f.ctx.capture('task');
  await new Promise(setImmediate); // It first waits for the shared settings.
  f.release();
  assert.equal(await promise,true);
  assert.match(f.bodies[0].title,/only to X, Threads/);
  assert.ok(f.bodies[0].note.endsWith('\ntask'));
  assert.equal(f.bodies[0].start,false);
  assert.equal(f.elements['capture-social'].checked,false);
});

test('one post can carry two languages in order, with instructions, and saved choices still apply',async()=>{
  const f=setupSocial({socialTargets:'X,Threads,LinkedIn,Discord','socialLanguage:X':'ja',
    'socialLanguage:LinkedIn':'en+ja','socialNote:LinkedIn':' 間に区切り線\nを入れる ',
    'socialLanguage:Facebook':'en','socialNote:Facebook':'未選択','socialLanguage:Discord':'invalid'});
  let confirmed;
  f.ctx.window.confirm=message=>{confirmed=message; return true;};
  f.ctx.window.ConsolePaste.prepareText=async(text,files)=>({text,files});
  const promise=f.ctx.capture('一行目\n\n二行目');
  assert.equal(await promise,true);
  const rows='- X: 日本語\n- Threads: 原文\n'+
    '- LinkedIn: 英語 → 日本語（この順で1つの投稿にまとめる）／指示: 間に区切り線 を入れる\n- Discord: 原文';
  assert.ok(confirmed.includes(rows));
  assert.ok(f.bodies[0].note.includes(rows));
  assert.doesNotMatch(f.bodies[0].note,/Facebook|未選択/);
  assert.ok(f.bodies[0].note.endsWith('\n一行目\n\n二行目'));
});

test('every network with languages and instructions fits the server limits',async()=>{
  for (const lang of ['ja','en']) {
    const names=['Bluesky','X','Threads','LinkedIn','Instagram','Facebook','Mastodon','Discord','Substack Notes'];
    const settings={socialTargets:names.join(',')};
    for (const name of names) Object.assign(settings,{['socialLanguage:'+name]:'en+ja',['socialNote:'+name]:'x'.repeat(500)});
    const f=setupSocial(settings,lang);
    f.ctx.window.confirm=()=>true;
    let limit;
    f.ctx.window.ConsolePaste.prepareText=async(text,files,max)=>{limit=max;return {text:'converted',files:['u']};};
    assert.equal(await f.ctx.capture('y'.repeat(3900)),true);
    const {title,note,files}=f.bodies[0];
    assert.ok(title.length<=200,`${lang}: title is ${title.length}`);
    assert.ok(limit>0 && title.length+note.length<=4000);
    // The conditions stay in the request; only the post itself moves to the file.
    assert.match(note,/Substack Notes/);
    assert.match(note,/message\.txt/);
    assert.deepEqual(Array.from(files),['u']);
  }
});

// One server shared by several browsers, each with its own localStorage.
function socialBrowser(server, stored={}) {
  const toasts=[], ctx={window:{},LANG:'en',T:{},toast:text=>toasts.push(text),console:{warn(){}},
    localStorage:{getItem:key=>stored[key] ?? null,setItem:(key,value)=>{stored[key]=String(value);}},
    api:async(path,{method='GET',body}={})=>{
      assert.equal(path,'/defaults/social');
      server.calls=(server.calls || 0)+1;
      if (server.error) throw Object.assign(new Error('failed'),{status:server.error});
      if (method==='POST') server.networks=JSON.parse(JSON.stringify(body.networks));
      return {networks:server.networks ?? null};
    }};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('claude_discord/console/static/social.js','utf8'),ctx);
  return {social:ctx.window.ConsoleSocial,stored,toasts};
}

test('choices saved in one browser are used in another',async()=>{
  const server={};
  const pc=socialBrowser(server,{socialTargets:'X,LinkedIn','socialLanguage:LinkedIn':'en+ja','socialNote:LinkedIn':'divider'});
  await pc.social.migrate();
  const phone=socialBrowser(server);
  await phone.social.load();
  assert.deepEqual(Array.from(phone.social.targets()),['X','LinkedIn']);
  assert.equal(phone.social.confirmText(0),pc.social.confirmText(0));
  assert.match(phone.social.confirmText(0),/divider/);
});

test('choices already on the server win over a browser that never shared its own',async()=>{
  const server={networks:[{name:'X',on:true,language:'ja',note:''}]};
  const old=socialBrowser(server,{socialTargets:'Discord','socialNote:X':'old'});
  await old.social.migrate();
  assert.deepEqual(Array.from(old.social.targets()),['X']);
  assert.doesNotMatch(old.social.confirmText(0),/old/);
  assert.equal(server.networks[0].name,'X');
});

test('start-up asks the server only when this browser has unshared choices',async()=>{
  const server={};
  await socialBrowser(server).social.migrate();
  assert.equal(server.calls,undefined);
  const pc=socialBrowser(server,{socialTargets:'X'});
  await pc.social.migrate();
  const calls=server.calls;
  await pc.social.migrate();
  assert.equal(server.calls,calls);
});

test('a save the server missed is kept, reported and shared on the next load',async()=>{
  const server={networks:[{name:'Discord',on:true,language:'',note:''}],error:500};
  const f=socialBrowser(server,{socialTargets:'X'});
  await f.social.share();
  assert.equal(f.toasts.length,1);
  await f.social.load();
  assert.deepEqual(Array.from(f.social.targets()),['X']);
  server.error=0;
  await f.social.load();
  assert.deepEqual(Array.from(f.social.targets()),['X']);
  assert.ok(server.networks.find(n=>n.name==='X').on);
  assert.equal(server.networks.find(n=>n.name==='Discord').on,false);
});

test('a capture waits for the shared choices before it asks for confirmation',async()=>{
  const settings={}, f=setupSocial(settings,'en');
  f.ctx.window.ConsoleSocial.ready=async()=>{settings.socialTargets='Threads';};
  let message;
  f.ctx.window.confirm=text=>{message=text; return false;};
  assert.equal(await f.ctx.capture('task'),false);
  assert.match(message,/- Threads: Original/);
});
