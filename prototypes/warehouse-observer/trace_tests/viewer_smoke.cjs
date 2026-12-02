// Unit exercise of the viewer's JavaScript with a stub drawing surface.
// This is not a browser render or accessibility test.
const fs = require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
for(const name of ['normal','normal-seed2','normal-seed3','unsafe','fairness']){
 const html=fs.readFileSync(path.join(__dirname,'../p_trace/examples',name,'index.html'),'utf8');
 const source=html.match(/<script>([\s\S]*)<\/script>/)[1];
 const elements=new Map();let drawings=0,callback;
 const ctx=new Proxy({}, {get:(obj,key)=>obj[key]||(()=>drawings++),set:(obj,key,value)=>(obj[key]=value,true)});
 const document={getElementById(id){if(!elements.has(id))elements.set(id,{value:id==='speed'?'650':'0',getContext:()=>ctx});return elements.get(id);}};
 const context=vm.createContext({document,console,setInterval:fn=>(callback=fn,1),clearInterval:()=>{callback=null;}});
 vm.runInContext(source,context);
 assert.ok(drawings>0);assert.match(elements.get('status').textContent,/Event 1 \/ /);
 elements.get('next').onclick();assert.match(elements.get('status').textContent,/Event 2 \/ /);
 elements.get('prev').onclick();assert.match(elements.get('status').textContent,/Event 1 \/ /);
 elements.get('play').onclick();callback();assert.match(elements.get('status').textContent,/Event 2 \/ /);
 elements.get('seek').oninput({target:{value:elements.get('seek').max}});
 assert.equal(elements.get('play').textContent,'Play');
 if(name.startsWith('normal'))assert.doesNotMatch(elements.get('event').textContent,/TRACE STOPS AT ASSERTION/);
 else assert.match(elements.get('event').textContent,/TRACE STOPS AT ASSERTION/);
 assert.match(elements.get('heading').textContent,name.startsWith('normal')?/NORMAL EXECUTION/:/COUNTEREXAMPLE/);
 console.log(name+': controls, raw record, terminal outcome and heading passed (stub DOM only)');
}
