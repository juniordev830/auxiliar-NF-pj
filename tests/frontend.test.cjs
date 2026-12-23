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
  const response = value => ({ok:true,status:200,json:async()=>value});
  const fetch = async (url,options={}) => {
    if (options.method === 'DELETE') {
      const id = Number(url.match(/\/lancamentos\/(\d+)/)?.[1]);
      writes.push({url,method:'DELETE',body:null});
      const index = rows.findIndex(row => row.id === id);
      if (index >= 0) rows.splice(index,1);
      return {ok:true,status:204};
    }
    if (options.method === 'POST' || options.method === 'PUT') {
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
});
