"""Visual recursive editor; persisted references are explicit snapshots."""
import copy
import json
import math
import uuid
import streamlit as st
from services.remote import SOURCE
from ui import selection_labels as sl

OPS={'greater_equal':'≥','greater_than':'>','less_equal':'≤','less_than':'<','equal':'=','not_equal':'≠','between':'entre','is_null':'é nulo','is_not_null':'não é nulo'}

def node(expr):
    op=expr.get('operator')
    n={'id':uuid.uuid4().hex,'expr':copy.deepcopy(expr),'children':[]}
    if op in ('and','or'): n['children']=[node(x) for x in expr['conditions']]
    elif op=='not': n['children']=[node(expr['condition'])]
    return n

def leaf(tags): return node(dict(operator='equal',signal=None,value=0.0))
def group(tags): return node(dict(operator='and',conditions=[]))

def compile_tree(n,tags,depth=0):
    if depth>12: raise ValueError('Máximo de 12 níveis de grupos')
    e=copy.deepcopy(n['expr']); op=e['operator']; children=n['children']
    if op in ('and','or'):
        if not children: raise ValueError('Adicione pelo menos uma condição')
        if len(children)==1: return compile_tree(children[0],tags,depth+1)
        e['conditions']=[compile_tree(c,tags,depth+1) for c in children]
    elif op=='not':
        if len(children)!=1: raise ValueError('NÃO exige exatamente uma condição')
        e['condition']=compile_tree(children[0],tags,depth+1)
    elif op=='duration_filter':
        # Preserve RC2.3 payload, including statistical reference settings.
        compile_tree(node(e['condition']),tags,depth+1)
    elif op in OPS:
        if e.get('signal') not in tags: raise ValueError('Sinal indisponível: '+str(e.get('signal')))
        fields=['minimum','maximum'] if op=='between' else [] if op in ('is_null','is_not_null') else ['value']
        for f in fields:
            if not isinstance(e.get(f),(int,float)) or not math.isfinite(e[f]): raise ValueError('Valor numérico inválido')
        if op=='between' and e['minimum']>e['maximum']: raise ValueError('Limites invertidos')
    else: raise ValueError('Operador não suportado no editor: '+str(op))
    return e

def preview(e):
    op=e['operator']
    if op in ('and','or'): return '('+(' E ' if op=='and' else ' OU ').join(map(preview,e['conditions']))+')'
    if op=='not': return 'NÃO ('+preview(e['condition'])+')'
    if op=='duration_filter': return 'DURAÇÃO('+preview(e['condition'])+') '+e.get('comparison','greater_equal')+' '+str(e.get('minimum',0))+' ['+e.get('mode','fixed')+']'
    if op=='between': return f"{e['signal']} entre {e['minimum']} e {e['maximum']}"
    return f"{e['signal']} {OPS[op]} {e.get('value','')}".strip()

def draw(n,tags,labels,registered,depth=0):
    e=n['expr']; op=e['operator']; k='vb_'+n['id']; children=n['children']
    if op in ('and','or','not'):
        with st.container(border=True):
            choices=['and','or'] if op!='not' else ['not']
            e['operator']=st.selectbox('Operador do grupo',choices,index=choices.index(op),format_func=lambda x:{'and':'E — todas','or':'OU — qualquer','not':'NÃO'}[x],key=k+'logic')
            for i,c in enumerate(list(children)):
                st.caption(f'Regra / grupo {i+1}')
                draw(c,tags,labels,registered,depth+1)
                if op!='not' and st.button('Remover item',key=k+'del'+c['id']): children.remove(c); st.rerun()
            if op!='not' and depth<10:
                a,b,c=st.columns(3)
                if a.button('+ Regra',key=k+'leaf'): children.append(leaf(tags)); st.rerun()
                if b.button('+ Grupo',key=k+'group'): children.append(group(tags)); st.rerun()
                if c.button('+ NÃO',key=k+'not'): children.append(node({'operator':'not','condition':leaf(tags)['expr']})); st.rerun()
                if registered:
                    selected=st.selectbox('Condition existente (cópia)',list(registered),index=None,placeholder='Selecione uma condição (opcional)',key=k+'ref')
                    if st.button('Inserir cópia',key=k+'insert',disabled=selected is None):
                        children.append(node(registered[selected])); st.rerun()
            if op=='not' and depth<10:
                if st.button('Substituir conteúdo por grupo',key=k+'replace'): children[:]=[group(tags)]; st.rerun()
    elif op=='duration_filter':
        st.info('Filtro temporal existente — parâmetros preservados; edite no painel temporal ou JSON.')
        st.text(preview(e))
    elif op in OPS:
        a,b,c=st.columns([2,1,2]); options=list(dict.fromkeys(tags+([e['signal']] if e.get('signal') and e['signal'] not in tags else [])))
        sig=a.selectbox('Sinal',options,index=options.index(e['signal']) if e.get('signal') in options else None,placeholder='Selecione um sinal',format_func=labels,key=k+'sig')
        op=b.selectbox('Comparação',list(OPS),index=list(OPS).index(op),format_func=OPS.get,key=k+'op')
        result={'operator':op,'signal':sig}
        if op=='between':
            result['minimum']=c.number_input('Mínimo',value=float(e.get('minimum',0)),key=k+'lo'); result['maximum']=c.number_input('Máximo',value=float(e.get('maximum',100)),key=k+'hi')
        elif op not in ('is_null','is_not_null'): result['value']=c.number_input('Valor',value=float(e.get('value',0)),key=k+'val')
        n['expr']=result
    else: st.error('Operador não editável: '+str(op))

def render_builder(tags,tag_rows,defs,save):
    with st.expander('Construtor visual — grupos e subgrupos',expanded=True):
        rows={r['condition_id']:r for r in sl.newest(defs.get('conditions',[]),'condition_id')}
        registered={k:json.loads(r['expression']) if isinstance(r['expression'],str) else r['expression'] for k,r in rows.items()}
        scope='vb_state_'+str(SOURCE.get()); state=st.session_state
        def reset():
            state[scope+'_choice']=''
            state.pop(scope,None)
        st.button('+ Nova Condition',key=scope+'_new',on_click=reset)
        choice=st.selectbox('Condition para editar',['']+list(rows),format_func=lambda x:x or 'Nova Condition',key=scope+'_choice')
        if scope not in state or state[scope]['choice']!=choice or st.button('Recarregar / limpar',key=scope+'_reload'):
            r=rows.get(choice,{})
            state[scope]={'choice':choice,'tree':node(registered[choice]) if choice else group(tags),'id':uuid.uuid4().hex,'name':r.get('name') or r.get('condition_name') or '', 'desc':r.get('description') or ''}
        d=state[scope]; k=d['id']; tree=d['tree']
        cid=st.text_input('ID da Condition',value=choice,key=k+'cid',disabled=bool(choice)); name=st.text_input('Nome',value=d['name'],key=k+'name'); desc=st.text_input('Descrição',value=d['desc'],key=k+'desc')
        if st.button('Envolver expressão em grupo E',key=k+'wrap'):
            d['tree']=node({'operator':'and','conditions':[]}); d['tree']['children']=[tree,leaf(tags)]; st.rerun()
        if st.button('Negar expressão inteira',key=k+'neg'):
            d['tree']=node({'operator':'not','condition':{'operator':'equal','signal':tags[0],'value':0}}); d['tree']['children']=[tree]; st.rerun()
        st.caption('Editando '+choice if choice else 'Nova Condition — adicione regras ou grupos.')
        draw(tree,tags,sl.fmt(sl.signals(tag_rows)),registered)
        try: expr=compile_tree(tree,tags); st.text(preview(expr))
        except Exception as exc: st.warning(str(exc)); return False
        with st.expander('JSON gerado'): st.json(expr)
        confirm=st.checkbox('Confirmo atualizar a definição existente',key=k+'confirm') if choice else True
        if st.button('Salvar composição',key=k+'save',disabled=not confirm):
            try:
                if not choice and cid.strip() in rows: raise ValueError('ID existente: selecione para editar')
                save(cid,name,expr,desc,create_only=not bool(choice)); st.success('Condition salva'); return True
            except Exception as exc: st.error(str(exc))
    return False
