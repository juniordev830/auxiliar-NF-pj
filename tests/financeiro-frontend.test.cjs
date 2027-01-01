const test=require('node:test');
const assert=require('node:assert/strict');
const {periodQuery,dateLabel,dayRows,bucketRows}=require('../ControladorGastos/wwwroot/js/financeiro-utils.js');
test('período valida formato e limites',()=>{
  assert.equal(periodQuery('2026-05').toString(),'ano=2026&mes=05');
  for(const value of ['','1999-12','2201-01','2026-13','2026-1'])assert.throws(()=>periodQuery(value));
});
test('datas não mudam de dia por fuso horário',()=>assert.equal(dateLabel('2026-05-10'),'10/05/2026'));
test('linhas preservam valores e identificam faixas',()=>{
  const rows=dayRows([{data:'2026-05-10',receitas:0.3,despesas:0.01,saldo:0.29,quantidade:3}]);
  assert.equal(rows[0][0],'10/05/2026');
  assert.match(rows[0][3],/0,29/);
  assert.equal(rows[0][4],'3');
  assert.equal(bucketRows([{nome:'ATE_7_DIAS',aReceber:10,aPagar:2,saldoPrevisto:8,quantidade:1}])[0][0],'1 a 7 dias');
  assert.deepEqual(dayRows([]),[]);
});

const {validateReports}=require('../ControladorGastos/wwwroot/js/financeiro-utils.js');
const emptyBuckets=()=>['ATRASADO','HOJE','ATE_7_DIAS','ATE_30_DIAS','MAIS_DE_30_DIAS','SEM_VENCIMENTO'].map(nome=>({nome,aReceber:0,aPagar:0,saldoPrevisto:0,quantidade:0}));
const fixture=()=>({
 cash:{ano:2028,mes:2,receitas:0.3,despesas:0.01,saldo:0.29,quantidade:2,dias:[
  {data:'2028-02-29',receitas:0.3,despesas:0.01,saldo:0.29,quantidade:2}]},
 bills:{referencia:'2028-02-29',aReceber:0.1,aPagar:0.2,quantidade:2,faixas:emptyBuckets()}
});
function sample(){const {cash,bills}=fixture();Object.assign(bills.faixas[1],{aReceber:0.1,aPagar:0.2,saldoPrevisto:-0.1,quantidade:2});return {cash,bills};}
test('relatórios conciliados aceitam centavos, bissexto e saldo negativo',()=>{
 const {cash,bills}=sample();const copy=structuredClone({cash,bills});
 assert.doesNotThrow(()=>validateReports(cash,bills,'2028-02','2028-02-29'));
 assert.deepEqual({cash,bills},copy);
});
test('relatórios divergentes falham antes de exibir valores',()=>{
 for(const mutate of [
  x=>x.cash.ano=2029,x=>x.cash.mes=3,x=>x.cash.dias[0].data='2028-03-01',
  x=>x.cash.dias[0].data='2028-02-30',x=>x.cash.dias.push({...x.cash.dias[0]}),
  x=>x.cash.receitas='0.30',x=>x.cash.despesas=-0.01,x=>x.cash.saldo=0.28,
  x=>x.cash.quantidade=3,x=>x.cash.dias[0].saldo=0.291,x=>x.cash.dias[0].quantidade=0,
  x=>x.cash.dias[0].receitas=NaN,x=>x.cash.receitas=Infinity,
  x=>x.cash.receitas=1e14,x=>x.bills.referencia='2028-03-01',
  x=>x.bills.faixas.pop(),x=>x.bills.faixas[1].nome='ATRASADO',
  x=>x.bills.faixas[1].nome='OUTRO',x=>x.bills.faixas[1].saldoPrevisto=0,
  x=>x.bills.faixas[1].quantidade=-1,x=>x.bills.aPagar=0.21,
  x=>x.bills.quantidade=3,x=>x.bills.faixas[1].quantidade=0,
  x=>x.cash.dias=null,x=>x.bills.faixas=[null],x=>x.cash=null
 ]) { const data=sample();mutate(data);assert.throws(()=>validateReports(data.cash,data.bills,'2028-02','2028-02-29'),/Relatórios inconsistentes/); }
});
test('relatórios vazios coerentes são aceitos',()=>{
 const {cash,bills}=fixture();Object.assign(cash,{receitas:0,despesas:0,saldo:0,quantidade:0,dias:[]});
 Object.assign(bills,{aReceber:0,aPagar:0,quantidade:0});
 assert.doesNotThrow(()=>validateReports(cash,bills,'2028-02','2028-02-29'));
});

test('painel mantém resultados ocultos diante de resposta inconsistente e recupera na atualização', async()=>{
 const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
 const api=require('../ControladorGastos/wwwroot/js/financeiro-utils.js');
 const {latestRequest}=require('../ControladorGastos/wwwroot/js/utils.js');
 const nodes=new Map();
 class Element {
  value='';textContent='';hidden=false;children=[];events={};
  replaceChildren(){this.children=[];this.textContent='';}
  append(...children){this.children.push(...children);}
  addEventListener(event,handler){this.events[event]=handler;}
  checkValidity(){return true;}
 }
 const get=id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
 let data=sample(),calls=[];
 const fetch=async(url,options)=>{
   calls.push({url,options});
   return {ok:true,status:200,json:async()=>url.includes('fluxo-caixa')?data.cash:data.bills};
 };
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ControladorGastos/wwwroot/js/financeiro.js'),'utf8'),{
   document:{getElementById:get,createElement:()=>new Element()},
   PjUtils:{localDate:()=> '2028-02-29',latestRequest},FinanceiroUtils:api,
   window:{addEventListener(){}},fetch,URLSearchParams,DOMException,setTimeout:()=>0,clearTimeout(){}
 });
 get('token').value='synthetic';data.cash.saldo=0.28;get('access').events.click();
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(get('results').hidden,true);
 assert.match(get('status').textContent,/Relatórios inconsistentes/);
 assert.equal(get('income').textContent,'');
 data=sample();await get('refresh').events.click();
 assert.equal(get('results').hidden,false);
 assert.match(get('balance').textContent,/0,29/);
 assert.equal(calls.length,4);
 assert.ok(calls.every(x=>x.options.headers.Authorization==='Bearer synthetic'));
 get('logout').events.click();
 assert.equal(get('results').hidden,true);
 assert.equal(get('income').textContent,'');
});
