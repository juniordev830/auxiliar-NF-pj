const test = require('node:test');
const assert = require('node:assert/strict');
const {localDate, latestRequest} = require('../ControladorGastos/wwwroot/js/utils.js');
test('data local é calculada no instante informado, inclusive após meia-noite',()=>{
  assert.equal(localDate(new Date(2026,10,24,23,59)), '2026-11-24');
  assert.equal(localDate(new Date(2026,10,25,0,1)), '2026-11-25');
});
test('consulta nova invalida a anterior; logout invalida a atual',()=>{
  const requests = latestRequest();
  const first = requests.begin(), second = requests.begin();
  assert.equal(first.signal.aborted,true);
  assert.equal(first.current(),false);
  assert.equal(second.current(),true);
  requests.cancel();
  assert.equal(second.current(),false);
});

test('duplicar não herda versão; editar e registrar pagamento enviam a versão atual', async () => {
  const vm = require('node:vm');
  const fs = require('node:fs');
  const path = require('node:path');
  const original = {id:17,descricao:'Serviço',tipo:'RECEITA',categoria:'Trabalho',contraparte:'Cliente',valor:123.45,
    competencia:'2026-11-20T00:00:00',vencimento:'2026-11-21T00:00:00',dataPagamento:'2026-11-21T00:00:00',status:'PAGO',versao:7};
  const rows = [structuredClone(original)];
  const elements = new Map();
  class Element {
    constructor(){this.value='';this.textContent='';this.children=[];this.events={};}
    addEventListener(type,fn){this.events[type]=fn;}
    append(...children){this.children.push(...children);}
    replaceChildren(...children){this.children=children;}
    click(){return this.events.click?.({preventDefault(){}});}
    focus(){}
    reset(){for(const id of ['descricao','tipo','categoria','contraparte','valor','competencia','vencimento','pagamento']) get(id).value='';}
  }
  const get = id => {if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  const writes=[];
  let deferredWrite, deferredExport;
  let deferredWriteRequests = 0;
  const response = value => ({ok:true,status:200,json:async()=>value});
  const fetch = async (url,options={}) => {
    if (url.includes('/exportar.csv') && deferredExport) return deferredExport;
    if (options.method === 'DELETE') {
      const id = Number(url.match(/\/lancamentos\/(\d+)/)?.[1]);
      writes.push({url,method:'DELETE',body:null});
      const index = rows.findIndex(row => row.id === id);
      if (index >= 0) rows.splice(index,1);
      return {ok:true,status:204};
    }
    if (options.method === 'POST' || options.method === 'PUT') {
      if (deferredWrite) { deferredWriteRequests++; return deferredWrite; }
      const body=JSON.parse(options.body);
      writes.push({url,method:options.method,body});
      if(options.method==='POST') rows.push({...body,id:18,status:'PENDENTE'});
      return response(rows.at(-1));
    }
    return response(url.includes('/resumo')?{quantidadeAtrasada:0}:{total:rows.length,items:rows});
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ControladorGastos/wwwroot/js/app.js'),'utf8'),{
    document:{getElementById:get,createElement:()=>new Element()},
    PjUtils:{localDate:()=> '2026-11-30',latestRequest}, fetch,URLSearchParams,DOMException,Intl,
    setTimeout:()=>0,clearTimeout:()=>{},confirm:()=>true
  });
  get('access-token').value='test-token';get('authorize').click();
  await new Promise(resolve=>setImmediate(resolve));
  const buttons = () => get('tabela').children[0].children.at(-1).children;
  buttons().find(b=>b.textContent==='Editar').click();
  assert.equal(get('pagamento').value,'2026-11-21');
  buttons().find(b=>b.textContent==='Duplicar').click();
  assert.equal(get('competencia').value,'2026-11-30');
  assert.equal(get('vencimento').value,'');
  assert.equal(get('pagamento').value,'');
  assert.equal(get('valor').value,123.45);
  get('cancel-edit').click();
  assert.equal(get('form-title').textContent,'Novo lançamento');
  assert.equal(writes.length,0);
  buttons().find(b=>b.textContent==='Duplicar').click();
  await get('form').events.submit({preventDefault(){}});
  assert.equal(writes.length,1);
  assert.equal(writes[0].method,'POST');
  assert.equal(writes[0].url,'/api/pj/lancamentos');
  assert.equal(Object.hasOwn(writes[0].body,'versao'),false);
  assert.equal(writes[0].body.dataPagamento,null);
  assert.equal(writes[0].body.vencimento,null);
  assert.equal(rows[1].id,18);
  assert.deepEqual(rows[0],original);

  buttons().find(b=>b.textContent==='Editar').click();
  await get('form').events.submit({preventDefault(){}});
  assert.equal(writes[1].method,'PUT');
  assert.equal(writes[1].url,'/api/pj/lancamentos/17');
  assert.equal(writes[1].body.versao,7);

  await buttons().find(b=>b.textContent==='Reabrir').click();
  assert.equal(writes[2].method,'PUT');
  assert.equal(writes[2].url,'/api/pj/lancamentos/17/pagamento');
  assert.deepEqual(writes[2].body,{dataPagamento:null,versao:7});

  await buttons().find(b=>b.textContent==='Excluir').click();
  assert.equal(writes[3].method,'DELETE');
  assert.equal(writes[3].url,'/api/pj/lancamentos/17?versao=7');

  // Headers from session A arrive, but parsing the response body is delayed.
  for (const mode of ['success', 'error', 'network']) {
    let finish, reject, parsing = false;
    deferredWrite = mode === 'network' ? new Promise((resolve, fail) => { reject=fail; })
      : Promise.resolve({ok:mode==='success',status:mode==='success'?201:400,json:()=> {
          parsing=true; return new Promise(resolve => {finish=resolve;});
        }});
    get('descricao').value='Session A synthetic draft';
    const old = get('form').events.submit({preventDefault(){}});
    await new Promise(resolve=>setImmediate(resolve));
    if (mode !== 'network') assert.equal(parsing,true);
    get('logout').click();
    get('access-token').value='other-test-token';get('authorize').click();
    await new Promise(resolve=>setImmediate(resolve));
    get('descricao').value='Session B synthetic draft';
    const before = get('notice').textContent;
    if (mode==='network') reject(new Error('old session error'));
    else finish({error:'old session error'});
    await old;
    assert.equal(get('descricao').value,'Session B synthetic draft');
    assert.equal(get('notice').textContent,before);
    assert.equal(get('save').disabled,false);
    deferredWrite=undefined;
  }

  // An old export failure must not put its diagnostic into the next session.
  let rejectExport;
  deferredExport = new Promise((resolve,reject)=>{rejectExport=reject;});
  const exporting=get('exportar').click();
  await new Promise(resolve=>setImmediate(resolve));
  get('logout').click();
  get('access-token').value='future-test-token';get('authorize').click();
  await new Promise(resolve=>setImmediate(resolve));
  const noticeBefore = get('notice').textContent;
  rejectExport(new Error('old export error'));
  await exporting;
  assert.equal(get('notice').textContent,noticeBefore);
  deferredExport=undefined;

  // Completion of an old save cannot enable the newer save button.
  let rejectOld, rejectNew;
  deferredWrite = new Promise((resolve,reject)=>{rejectOld=reject;});
  const oldSaving=get('form').events.submit({preventDefault(){}});
  get('logout').click();
  get('access-token').value='last-test-token';get('authorize').click();
  deferredWrite = new Promise((resolve,reject)=>{rejectNew=reject;});
  const newSaving=get('form').events.submit({preventDefault(){}});
  rejectOld(new Error('old write error'));
  await oldSaving;
  assert.equal(get('save').disabled,true);
  rejectNew(new Error('new write error'));
  await newSaving;
  assert.equal(get('save').disabled,false);
  assert.equal(get('notice').textContent,'Falha ao salvar lançamento.');

  // While a save is in flight, a new draft must not be discarded.
  let finishSave;
  deferredWrite = new Promise(resolve=>{finishSave=resolve;});
  const requestsBeforeSave = deferredWriteRequests;
  get('descricao').value='Draft being saved';
  get('competencia').value='2026-11-30';
  const pendingSave=get('form').events.submit({preventDefault(){}});
  await new Promise(resolve=>setImmediate(resolve));
  const duplicateSave=get('form').events.submit({preventDefault(){}});
  await new Promise(resolve=>setImmediate(resolve));
  // A manual edit to the form is allowed while the first save completes.
  get('descricao').value='Next synthetic draft';
  get('form').events.input?.({});
  assert.equal(deferredWriteRequests-requestsBeforeSave,1,'only one save may be dispatched');
  finishSave({ok:true,status:201,json:async()=>({})});
  await Promise.all([pendingSave,duplicateSave]);
  assert.equal(get('descricao').value,'Next synthetic draft');
  assert.match(get('notice').textContent,/Rascunho atual preservado/);
  assert.equal(get('save').disabled,false);

  // Switching to another existing entry while a request is pending is also safe.
  let finishEdit;
  deferredWrite = new Promise(resolve=>{finishEdit=resolve;});
  const pendingEdit=get('form').events.submit({preventDefault(){}});
  await new Promise(resolve=>setImmediate(resolve));
  buttons().find(b=>b.textContent==='Duplicar').click();
  const nextDescription=get('descricao').value;
  finishEdit({ok:true,status:201,json:async()=>({})});
  await pendingEdit;
  assert.equal(get('descricao').value,nextDescription);
  assert.equal(get('form-title').textContent,'Duplicar lançamento');
  deferredWrite=undefined;
});

test('CSV: mudança de período, nova exportação e logout invalidam downloads pendentes', async () => {
  const vm = require('node:vm');
  const fs = require('node:fs');
  const path = require('node:path');
  const elements = new Map(), exports = [], downloads = [], revoked = [];
  const timers = [];
  class Element {
    constructor(){this.value='';this.textContent='';this.children=[];this.events={};}
    addEventListener(type, fn){this.events[type]=fn;}
    append(...nodes){this.children.push(...nodes);}
    replaceChildren(...nodes){this.children=nodes;}
    reset(){}
    remove(){}
    click(){if(this.download) downloads.push(this.download); else return this.events.click?.({preventDefault(){}});}
  }
  const get = id => {if(!elements.has(id)) elements.set(id,new Element()); return elements.get(id);};
  const fetch = (url, options={}) => {
    if(url.includes('/exportar.csv')) return new Promise(resolve=>exports.push({url,options,resolve}));
    return Promise.resolve({ok:true,status:200,json:async()=>url.includes('/resumo')?{quantidadeAtrasada:0}:{total:0,items:[]}});
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ControladorGastos/wwwroot/js/app.js'),'utf8'),{
    document:{getElementById:get,createElement:()=>new Element(),body:new Element()},
    PjUtils:{localDate:()=> '2026-11-30',latestRequest},fetch,URLSearchParams,DOMException,Intl,
    URL:{createObjectURL:()=> 'blob:test',revokeObjectURL:url=>revoked.push(url)},
    setTimeout:fn=>{timers.push(fn);return timers.length;},clearTimeout:()=>{},confirm:()=>true
  });
  get('access-token').value='synthetic-token';get('authorize').click();
  const tick=()=>new Promise(resolve=>setImmediate(resolve));
  await tick();
  const first=get('exportar').click();
  get('periodo').value='2026-12';get('periodo').events.change();
  assert.equal(exports[0].options.signal?.aborted,true);
  exports[0].resolve({ok:true,status:200,blob:async()=>({})});
  await first;
  assert.deepEqual(downloads,[]);
  const second=get('exportar').click();
  const third=get('exportar').click();
  assert.equal(exports[1].options.signal.aborted,true);
  exports[1].resolve({ok:true,status:200,blob:async()=>({})});
  exports[2].resolve({ok:true,status:200,blob:async()=>({})});
  await Promise.all([second,third]);
  assert.deepEqual(downloads,['lancamentos-pj-2026-12.csv']);
  timers.at(-1)();
  assert.deepEqual(revoked,['blob:test']);
  const fourth=get('exportar').click();
  let finishBlob;
  exports[3].resolve({ok:true,status:200,blob:()=>new Promise(resolve=>{finishBlob=resolve;})});
  await tick();
  get('logout').click();
  assert.equal(exports[3].options.signal.aborted,true);
  finishBlob({});
  await fourth;
  assert.equal(downloads.length,1);
});
