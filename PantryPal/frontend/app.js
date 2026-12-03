const h=React.createElement;
let data=null, error='', mode='login', editItem=null;
const root=document.getElementById('root');
async function api(path,method='GET',body){const r=await fetch('/api/'+path,{method,headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})});const j=await r.json();if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:'Invalid input: check the values entered');return j;}
async function refresh(){try{data=await api('state');}catch(e){data=null;}render();}
async function act(fn){try{error='';await fn();await refresh();}catch(e){error=e.message;render();}}
const field=(name,label,type='text',value='',extra={})=>h('label',{key:name},label,h('input',{name,type,defaultValue:value,...extra}));
const btn=(label,fn,cls='')=>h('button',{type:'button',onClick:fn,className:cls},label);
const submit=label=>h('button',{type:'submit'},label);
const form=(id,children,fn)=>h('form',{id,key:id,onSubmit:e=>{e.preventDefault();const values=Object.fromEntries(new FormData(e.target));act(()=>fn(values));}},...children);
const section=(title,id,...children)=>h('section',{id},h('h2',null,title),...children);
const table=(headers,rows)=>h('table',null,h('thead',null,h('tr',null,headers.map(x=>h('th',{key:x},x)))),h('tbody',null,rows.map((row,i)=>h('tr',{key:i},row.map((v,j)=>h('td',{key:j},v))))));
const select=(name,label,options)=>h('label',null,label,h('select',{name},options.map(([v,t])=>h('option',{key:v,value:v},t))));
const note=s=>h('p',{className:'muted'},s);
const stat=(v,t)=>h('div',null,h('strong',null,v),t);
function render(){const header=h('header',null,h('div',null,h('h1',null,'PantryPal'),h('p',null,'Smart pantry & meal planning')),data?h('div',null,h('span',{id:'account'},data.email),' ',btn('Log out',()=>act(async()=>{await api('logout','POST');mode='login';editItem=null;}),'secondary')):null);
let content;if(!data){content=h('section',{className:'auth'},h('h2',null,mode==='login'?'Sign in':'Create an account'),form('auth-'+mode,[field('email','Email','email','',{required:true}),field('password','Password','password','',{required:true,minLength:8}),submit(mode==='login'?'Sign in':'Register')],v=>api(mode,'POST',v)),btn(mode==='login'?'Create account':'Back to sign in',()=>{mode=mode==='login'?'register':'login';error='';render();},'secondary'));}else{
const item=editItem||{};
content=h('div',null,
section('Waste dashboard','dashboard',h('div',{className:'stats'},stat(data.waste.expired_grams+' g','Expired quantity'),stat(data.waste.total_grams+' g','Total inventory'),stat(data.waste.percent+'%','Estimated waste')),note('Potential waste = expired inventory grams / total inventory grams. Today: '+data.today)),
section('Dietary preferences','preferences',form('prefs',[field('allergies','Allergies (comma-separated)','text',data.allergies),field('diet','Other dietary notes','text',data.diet),submit('Save preferences')],v=>api('preferences','PUT',v)),note('Known recipe allergens are filtered; dietary notes are stored for reference.')),
section('Pantry inventory','pantry',form('item-'+(item.id||'new'),[field('name','Ingredient','text',item.name||'',{required:true}),field('grams','Quantity (g)','number',item.grams||'',{required:true,step:'any'}),field('expiry','Expiration date','date',item.expiry||data.today,{required:true}),submit(item.id?'Save item':'Add item'),item.id?btn('Cancel',()=>{editItem=null;render();},'secondary'):null],async v=>{await api('items'+(item.id?'/'+item.id:''),item.id?'PUT':'POST',{...v,grams:Number(v.grams)});editItem=null;document.querySelector('form[id^="item-"]').reset();}),table(['Ingredient','Grams','Expiration','Status','Actions'],data.items.map(i=>[i.name,i.grams,i.expiry,i.status,h('span',null,btn('Edit '+i.name,()=>{editItem=i;render();},'secondary'),btn('Delete '+i.name,()=>act(()=>api('items/'+i.id,'DELETE')),'secondary'))]))),
h('div',{className:'grid'},section('Expiration alerts','alerts',note('Expired before today; upcoming within '+data.threshold+' days, inclusive.'),table(['Ingredient','Status'],data.items.filter(i=>i.status!=='Fresh').map(i=>[i.name,i.status]))),section('Recipe recommendations','recipes',table(['Recipe','Match','Near expiry'],data.recipes.map(r=>[r.name,r.score+'%',r.near])))),
section('Weekly meal plan','meals',form('meal',[select('recipe','Recipe',data.recipes.map(r=>[r.id,r.name])),select('day','Day',['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map(x=>[x,x])),select('slot','Meal',[['Lunch','Lunch'],['Dinner','Dinner']]),submit('Schedule meal')],v=>api('meals','POST',v)),table(['Day','Meal','Recipe','Action'],data.meals.map(m=>[m.day,m.slot,m.name+(m.safe?'':' (allergy warning)'),btn('Remove '+m.day+' '+m.slot,()=>act(()=>api('meals/'+m.day+'/'+m.slot,'DELETE')),'secondary')]))),
section('Shopping list','shopping',note('Missing ingredients across scheduled meals; stock is not deducted.'),btn('Generate shopping list',()=>act(async()=>{})),table(['Ingredient','Missing grams'],data.shopping.map(i=>[i.name,i.grams]))));}
ReactDOM.render(h('div',null,header,h('main',null,error?h('div',{className:'notice',role:'alert'},error):null,content)),root);}
refresh();
