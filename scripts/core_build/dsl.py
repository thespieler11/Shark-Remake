# Tiny Blueprint-graph DSL over UE 5.8 BlueprintGraphEditor python API
import unreal
BEL=unreal.BlueprintEditorLibrary
BGE=unreal.BlueprintGraphEditor
LOG=[]
def log(*a):
    s=' '.join(str(x) for x in a); LOG.append(s); unreal.log('[core] '+s)
T_REAL=None
def types():
    global T_REAL
    T={}
    for n in ['real','bool','int','string','name','text','byte']:
        T[n]=BEL.get_basic_type_by_name(n)
    T['float']=T['real']
    T['vector']=BEL.get_struct_type(unreal.Vector.static_struct())
    T['rotator']=BEL.get_struct_type(unreal.Rotator.static_struct())
    return T
class P:
    """pin wrapper"""
    def __init__(s,pin,node): s.pin=pin; s.node=node
class N:
    def __init__(s,g,node):
        s.g=g; s.n=node
    def pins(s): return {str(p.get_pin_name()):p for p in BEL.list_all_pins(s.n)}
    def __getitem__(s,k):
        ps=s.pins()
        if k in ps: return ps[k]
        # case-insensitive / partial fallback
        for name,p in ps.items():
            if name.lower()==k.lower(): return p
        for name,p in ps.items():
            if name.lower().replace(' ','')==k.lower().replace(' ',''): return p
        raise KeyError('pin %s not on %s (%s)'%(k,s.n.get_name(),list(ps)))
    def has(s,k):
        try: s[k]; return True
        except KeyError: return False
    @property
    def out(s):
        ps=s.pins()
        for k in ('ReturnValue','Output_Get','Result','AsBP','then'):
            pass
        for name,p in ps.items():
            if p.get_pin_direction()==unreal.EdGraphPinDirection.EGPD_OUTPUT and name not in('then','OutputDelegate') and not name.startswith('then'):
                if s.g._is_exec(p): continue
                return p
        raise KeyError('no output on '+s.n.get_name()+str(list(ps)))
class G:
    def __init__(s,bp,ge):
        s.bp=bp; s.ge=ge; s.cur=None; s.x=0; s.y=0
    def _pos(s,node):
        try: BEL.set_node_pos(node,unreal.Vector2D(s.x,s.y)) if hasattr(BEL,'set_node_pos') else None
        except Exception: pass
        s.x+=260
        if s.x>6000: s.x=0; s.y+=300
    def _is_exec(s,p):
        try:
            t=p.get_pin_type(); return str(t.get_editor_property('pin_category'))=='exec'
        except Exception:
            return str(p.get_pin_name()) in ('execute','then','else','exec')
    def wrap(s,node):
        if node is None: raise RuntimeError('node creation failed')
        s._pos(node); return N(s,node)
    # ---- value plumbing
    def put(s,node,pin,val):
        p=node[pin]
        if val is None: return
        if isinstance(val,N): val=val.out
        if isinstance(val,unreal.BlueprintGraphPin):
            ok=val.try_create_connection(p)
            if not ok: log('LINK FAIL',node.n.get_name(),pin,'<-',val.get_owning_node().get_name(),val.get_pin_name())
            return
        if isinstance(val,bool): val='true' if val else 'false'
        ok=p.set_pin_value(str(val))
        if not ok: log('SETVAL FAIL',node.n.get_name(),pin,val)
    def args(s,node,kw):
        for k,v in kw.items(): s.put(node,k,v)
        return node
    # ---- node factories
    def call(s,path,_exec=True,**kw):
        n=s.wrap(s.ge.add_call_function_node(path)); s.args(n,kw)
        if _exec and n.has('execute'): s.chain(n)
        return n
    def pure(s,path,**kw): return s.call(path,_exec=False,**kw)
    def node(s,name,_exec=True,**kw):
        n=s.wrap(s.ge.create_node_from_name(name,unreal.Vector2D(s.x,s.y),[])); s.args(n,kw)
        if _exec and n.has('execute'): s.chain(n)
        return n
    def get(s,var,cls=''):
        return s.wrap(s.ge.add_get_member_variable_node(var,cls) if cls else s.ge.add_get_member_variable_node(var))
    def lget(s,var): return s.wrap(s.ge.add_get_local_variable_node(var))
    def set(s,var,val=None,cls='',target=None):
        n=s.wrap(s.ge.add_set_member_variable_node(var,cls) if cls else s.ge.add_set_member_variable_node(var))
        if val is not None: s.put(n,var,val)
        if target is not None: s.put(n,'self',target)
        s.chain(n); return n
    def lset(s,var,val):
        n=s.wrap(s.ge.add_set_local_variable_node(var)); s.put(n,var,val); s.chain(n); return n
    def expr(_self,_text,**kw):
        import re as _re
        t=_text
        if '&&' in t or '||' in t or _re.search(r'!(?!=)',t):
            return _self._bexpr(t,kw)
        return _self._mexpr(t,kw)
    def _mexpr(_self,_text,kw):
        import re as _re
        used={k:v for k,v in kw.items() if _re.search(r'\b%s\b'%_re.escape(k),_text)}
        n=_self.wrap(_self.ge.create_node_from_name('|AddMathExpression...',unreal.Vector2D(_self.x,_self.y),[]))
        n.n.set_editor_property('expression',_text)
        _self.args(n,used); return n
    def _bexpr(_self,t,kw):
        import re as _re
        t=t.strip()
        def outer(t):
            if not(t.startswith('(') and t.endswith(')')): return False
            d=0
            for i,ch in enumerate(t):
                d+= ch=='('; d-= ch==')'
                if d==0 and i<len(t)-1: return False
            return True
        while outer(t): t=t[1:-1].strip()
        def split(t,op):
            parts=[];d=0;cur=''
            i=0
            while i<len(t):
                ch=t[i]
                if ch=='(': d+=1
                if ch==')': d-=1
                if d==0 and t.startswith(op,i): parts.append(cur); cur=''; i+=len(op); continue
                cur+=ch; i+=1
            parts.append(cur); return parts
        KML='/Script/Engine.KismetMathLibrary'
        for op,fnm in (('||','BooleanOR'),('&&','BooleanAND')):
            ps=split(t,op)
            if len(ps)>1:
                acc=_self._bexpr(ps[0],kw)
                for q in ps[1:]:
                    acc=_self.pure(KML+':'+fnm,A=acc,B=_self._bexpr(q,kw))
                return acc
        if t.startswith('!') and not t.startswith('!='):
            return _self.pure(KML+':Not_PreBool',A=_self._bexpr(t[1:],kw))
        if _re.fullmatch(r'[A-Za-z_]\w*',t):
            return kw[t] if t in kw else _self.get(t)
        return _self._mexpr(t,kw)
    # ---- exec flow
    def chain(s,n,inpin='execute'):
        if s.cur is not None:
            ok=s.cur.try_create_connection(n[inpin])
            if not ok: log('EXEC LINK FAIL ->',n.n.get_name())
        s.cur=n['then'] if n.has('then') else None
    def at(s,pin): s.cur=pin; return s
    def branch(s,cond):
        b=s.wrap(s.ge.add_branch_node()); s.put(b,'Condition',cond)
        if s.cur is not None: s.cur.try_create_connection(b['execute'])
        s.cur=None
        return b
    def seq(s,n=2):
        q=s.wrap(s.ge.create_node_from_name('Utilities|FlowControl|Sequence',unreal.Vector2D(s.x,s.y),[]))
        for i in range(n-2): s.ge.add_node_pin(q.n)
        if s.cur is not None: s.cur.try_create_connection(q['execute'])
        s.cur=None
        return q
    def IF(s,cond,then_fn,else_fn=None):
        """structured if; execution continues after"""
        q=s.seq(2)
        s.cur=q['then_0']; b=s.branch(cond)
        s.cur=b['then']; then_fn()
        if else_fn: s.cur=b['else']; else_fn()
        s.cur=q['then_1']
    def event(s,name):
        ev=s.ge.find_event_node(name)
        if ev is None:
            try:
                r=BEL.add_event_override(s.bp,name,unreal.IntPoint(0,-600))
                log('add_event_override',name,r)
            except Exception as e: log('add_event_override fail',name,e)
            ev=s.ge.find_event_node(name)
        n=N(s,ev); s.cur=n['then']; return n
    def custom(s,name,params=()):
        ev=s.ge.add_custom_event_node(name); n=s.wrap(ev)
        for pn,pt in params:
            try:
                ev.call_method('CreateUserDefinedPin',(pn,pt,unreal.EdGraphPinDirection.EGPD_OUTPUT))
            except Exception as e: log('custom pin fail',name,pn,e)
        s.cur=n['then']; return n
def reset_bp(bp):
    # reuse an asset this build created earlier: drop its graphs/nodes/variables (no asset deletion)
    for g in list(BEL.list_graphs(bp)):
        if g.get_name()!='EventGraph':
            try: BEL.remove_graph(bp,g)
            except Exception as e: log('remove graph',g.get_name(),e)
    ge=BGE.get_graph_editor(BEL.find_event_graph(bp))
    keep=[]; kill=[]
    for n in ge.list_all_nodes():
        if n.get_class().get_name()=='K2Node_Event': keep.append(n)
        else: kill.append(n)
    if kill: ge.remove_nodes(kill)
    for n in keep:
        for p in BEL.list_all_pins(n): p.break_pin_links()
    for v in list(BEL.list_member_variable_names(bp)):
        try: ge.remove_member_variable(v)
        except Exception as e: log('remove var',v,e)
    BEL.compile_blueprint(bp)
    return bp
def new_bp(path,name,parent):
    at=unreal.AssetToolsHelpers.get_asset_tools()
    full=path+'/'+name
    if unreal.EditorAssetLibrary.does_asset_exist(full):
        return reset_bp(unreal.load_asset(full))
    f=unreal.BlueprintFactory(); f.set_editor_property('parent_class',parent)
    return at.create_asset(name,path,unreal.Blueprint,f)
def evg(bp):
    return G(bp,BGE.get_graph_editor(BEL.find_event_graph(bp)))
def fn(bp,name,inputs=(),outputs=(),pure=False):
    ge=BGE.create_and_edit_function_graph(bp,name)
    for n,t in inputs: ge.add_graph_input_parameter(n,t)
    for n,t in outputs: ge.add_graph_output_parameter(n,t)
    if pure: ge.set_is_pure_function(True)
    g=G(bp,ge)
    entry=ge.find_graph_entry_pin()
    g.cur=entry
    return g
def var(bp,name,t,default=''):
    ge=BGE.get_graph_editor(BEL.find_event_graph(bp))
    ok=ge.add_member_variable(name,t,str(default))
    if not ok: log('var fail',name)
    try: BEL.set_blueprint_variable_instance_editable(bp,name,True)
    except Exception: pass
def compile(bp):
    BEL.compile_blueprint(bp)
    errs=[]
    for gname in BEL.list_graph_names(bp) if hasattr(BEL,'list_graph_names') else []:
        pass
    return errs

# ---------- extra helpers
MACROS='/Engine/EditorBlueprintResources/StandardMacros.StandardMacros'
def _g_FOR(s,first,last,body):
    m=s.wrap(s.ge.add_macro_node(MACROS+':ForLoop'))
    s.put(m,'FirstIndex',first); s.put(m,'LastIndex',last)
    if s.cur is not None: s.cur.try_create_connection(m['Exec'] if m.has('Exec') else m['execute'])
    s.cur=m['LoopBody']; body(m['Index'])
    s.cur=m['Completed']; return m
def _g_FOREACH(s,arr,body):
    m=s.wrap(s.ge.add_macro_node(MACROS+':ForEachLoop'))
    s.put(m,'Array',arr)
    if s.cur is not None: s.cur.try_create_connection(m['Exec'] if m.has('Exec') else m['execute'])
    s.cur=m['LoopBody']; body(m['Array Element'],m['Array Index'])
    s.cur=m['Completed']; return m
def _g_oget(s,obj,var,cls):
    n=s.get(var,cls); s.put(n,'self',obj); return n
def _g_oset(s,obj,var,val,cls):
    return s.set(var,val,cls,target=obj)
def _g_now(s):
    return s.pure('/Script/Engine.GameplayStatics:GetTimeSeconds')
def _g_ret(s,**kw):
    r=s.wrap(s.ge.add_return_node()); s.args(r,kw)
    if s.cur is not None: s.cur.try_create_connection(r['execute'])
    s.cur=None; return r
def _g_cast(s,obj,cls_obj,base_name='Actor',base_cls=None):
    c=s.node('Utilities|Casting|CastTo'+base_name,_exec=False)
    s.ge.retarget_node_class(c.n,(base_cls or unreal.Actor).static_class(),cls_obj)
    s.put(c,'Object',obj)
    if s.cur is not None: s.cur.try_create_connection(c['execute'])
    s.cur=c['then']
    return c
def _g_castout(s,c):
    for name,p in c.pins().items():
        if name.startswith('As'): return p
def _g_entry(s,name):
    ent=N(s,s.ge.find_graph_entry_pin().get_owning_node()); return ent[name]
def _g_play(s,sound,vol=1.0):
    return s.call('/Script/Engine.GameplayStatics:PlaySound2D',Sound=sound,VolumeMultiplier=vol)
def _g_play_at(s,sound,loc,vol=1.0):
    return s.call('/Script/Engine.GameplayStatics:PlaySoundAtLocation',Sound=sound,Location=loc,VolumeMultiplier=vol)
def _g_vec(s,x,y,z):
    return s.pure('/Script/Engine.KismetMathLibrary:MakeVector',X=x,Y=y,Z=z)
def _g_brk(s,v):
    return s.pure('/Script/Engine.KismetMathLibrary:BreakVector',InVec=v)
for _n in ['FOR','FOREACH','oget','oset','now','ret','cast','castout','entry','play','play_at','vec','brk']:
    setattr(G,_n,globals()['_g_'+_n])
def comp(bp,cls,name,parent_name=None):
    sds=unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    lib=unreal.SubobjectDataBlueprintFunctionLibrary
    hs=sds.k2_gather_subobject_data_for_blueprint(bp)
    parent=hs[0]
    if parent_name:
        for h in hs:
            o=lib.get_object(lib.get_data(h))
            if o and (o.get_name()==parent_name or o.get_name()==parent_name+'_GEN_VARIABLE'): parent=h
    elif len(hs)>1:
        parent=hs[1] if False else hs[0]
    for h in hs:
        o=lib.get_object(lib.get_data(h))
        if o and o.get_name() in (name, name+'_GEN_VARIABLE'): return o
    p=unreal.AddNewSubobjectParams(parent_handle=parent,new_class=cls,blueprint_context=bp)
    h,fail=sds.add_new_subobject(p)
    if str(fail): log('comp fail',name,fail)
    sds.rename_subobject(h,unreal.Text(name))
    return lib.get_object(lib.get_data(h))
def errors(bp):
    res=[]
    for gname in ['EventGraph']+[str(x) for x in (BEL.list_graph_names(bp) if hasattr(BEL,'list_graph_names') else [])]:
        pass
    for g in BEL.list_graphs(bp) if hasattr(BEL,'list_graphs') else []:
        ge=BGE.get_graph_editor(g)
        for n in ge.list_nodes_with_errors():
            try: msg=n.get_editor_property('error_msg')
            except Exception: msg='?'
            res.append('%s/%s: %s'%(g.get_name(),n.get_name(),msg))
    return res
def _g_vadd(s,a,b): return s.pure('/Script/Engine.KismetMathLibrary:Add_VectorVector',A=a,B=b)
def _g_vsub(s,a,b): return s.pure('/Script/Engine.KismetMathLibrary:Subtract_VectorVector',A=a,B=b)
def _g_vmul(s,a,f): return s.pure('/Script/Engine.KismetMathLibrary:Multiply_VectorFloat',A=a,B=f)
def _g_vlen(s,a): return s.pure('/Script/Engine.KismetMathLibrary:VSize',A=a)
def _g_vdot(s,a,b): return s.pure('/Script/Engine.KismetMathLibrary:Dot_VectorVector',A=a,B=b)
def _g_vnorm(s,a): return s.pure('/Script/Engine.KismetMathLibrary:Normal',A=a)
def _g_vdist(s,a,b): return s.pure('/Script/Engine.KismetMathLibrary:Vector_Distance',V1=a,V2=b)
def _g_loc(s,actor=None):
    n=s.pure('/Script/Engine.Actor:K2_GetActorLocation')
    if actor is not None: s.put(n,'self',actor)
    return n
for _n in ['vadd','vsub','vmul','vlen','vdot','vnorm','vdist','loc']:
    setattr(G,_n,globals()['_g_'+_n])
