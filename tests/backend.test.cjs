const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
test('every bundled question has a stable unique database id and a matching seed', () => {
 const html=fs.readFileSync('agent-interview-bank.html','utf8');
 const bank=JSON.parse(html.match(/const BANK = (\[.*\]);/)[1]);
 assert.ok(bank.length > 100);
 assert.equal(new Set(bank.map(q=>q.id)).size,bank.length);
 assert.ok(bank.every(q=>/^q_[a-f0-9]{64}$/.test(q.id)));
 const seed=fs.readFileSync('supabase/02-seed.sql','utf8');
 for(const q of bank) assert.ok(seed.includes(q.id));
});
test('inline and backend scripts parse',()=>{
 const html=fs.readFileSync('agent-interview-bank.html','utf8');
 for(const m of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)) new vm.Script(m[1]);
 new vm.Script(fs.readFileSync('supabase-client.js','utf8'));
});

test('cloud login, note save with empty HTTP 201, and logout clear private UI', async () => {
 const nodes=new Map();
 function node(){return {textContent:'',value:'',hidden:false,disabled:false,innerHTML:'',handlers:{},addEventListener(t,f){this.handlers[t]=f},querySelectorAll(){return []},reportValidity(){return true}}}
 for(const id of ['#auth-status','#cloud-status','#auth-form','#signout','#list','#auth-email','#auth-password','#signup'])nodes.set(id,node());
 nodes.get('#auth-email').value='a@example.test'; nodes.get('#auth-password').value='password123';
 const calls=[]; let renders=0;
 const q={id:'q_1',q:'Test'};
 const context={window:{SUPABASE_CONFIG:{url:'https://example.supabase.co',publishableKey:'sb_publishable_test'},addEventListener(){},confirm(){return true}},document:{querySelector(s){return nodes.get(s)}},BANK:[],esc:s=>String(s??'').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'),render(){renders++},renderSidebar(){},renderHead(){},updateStats(){},Date,Map,JSON,encodeURIComponent,fetch:async(url,opts)=>{
  calls.push({url,opts});let data,status=200;
  if(url.includes('/questions?'))data=[{id:'q_1',payload:q,reference_answer:'Answer',answer_sources:['javascript:bad','https://docs.test']}];
  else if(url.includes('/token?'))data={access_token:'test-token',refresh_token:'refresh',expires_in:3600,user:{id:'user-a',email:'a@example.test'}};
  else if(opts.method==='POST'&&url.includes('/question_notes?')){status=201;data=null}
  else if(url.includes('/question_notes?'))data=[];
  else{status=204;data=null}
  return {ok:true,status,text:async()=>data===null?'':JSON.stringify(data)};
 }};
 vm.createContext(context);vm.runInContext(fs.readFileSync('supabase-client.js','utf8'),context);
 await new Promise(r=>setImmediate(r));
 assert.equal(context.BANK.length,1);assert.equal(context.BANK[0].answer_sources.length,1);
 await nodes.get('#auth-form').handlers.submit({preventDefault(){}});
 await new Promise(r=>setImmediate(r));
 assert.equal(nodes.get('#signout').hidden,false);
 const editor=node(),textarea=node(),message=node(),save=node(),del=node();
 const section={dataset:{note:'q_1'},querySelector(s){return {'[data-editor]':editor,'textarea':textarea,'[data-note-status]':message}[s]},querySelectorAll(){return [save,del]}};
 const button=kind=>({disabled:false,closest(){return section},hasAttribute(a){return a===kind}});
 const load=button('data-load-note');
 await nodes.get('#list').handlers.click({target:{closest(){return load}}});
 textarea.value='<script>private</script>';
 nodes.get('#list').handlers.input({target:{value:textarea.value,matches(){return true},closest(){return section}}});
 assert.ok(context.window.privateNoteHtml('q_1').includes('&lt;script&gt;'));
 await nodes.get('#list').handlers.click({target:{closest(){return button('data-save-note')}}});
 assert.equal(message.textContent,'已保存，仅你可见');
 const post=calls.find(c=>c.url.includes('/question_notes?')&&c.opts.method==='POST');
 assert.equal(JSON.parse(post.opts.body).user_id,'user-a');
 await nodes.get('#signout').onclick();
 assert.ok(!context.window.privateNoteHtml('q_1').includes('private&lt;'));
 assert.equal(nodes.get('#auth-form').hidden,false);assert.ok(renders>=3);
});
