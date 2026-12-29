#!/usr/bin/env python3
"""DartLab Genome v0.1.0-preview agent-contract audit (stdlib only, deterministic).
Runs 1,200 schema/invariance probes over the six public engines, compares raw
engine behavior with a small validated adapter, writes results.json.
"""
import copy, json, math, platform, random, re, sys, time
from pathlib import Path
REPO = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent/'DartLab-Genome'
ENG = REPO/'engines'/'six-engine-preview'
sys.path.insert(0, str(ENG))
import regret_matching as rm, push_sum as ps, ramsey as ra, connectivity as co, queue_mm1 as qm, causal as ca

ENGINES = {}
def reg(name, fn, keys): ENGINES[name] = (fn, keys)
reg('regret_matching.regret', rm.regret, {'payoffs','steps'})
reg('push_sum.push_sum', ps.push_sum, {'initial','edges','steps'})
reg('ramsey.ramsey', ra.ramsey, {'nodes'})
reg('connectivity.graph', co.graph, {'nodes','edges'})
reg('queue_mm1.queue', qm.queue, {'arrival_rate','service_rate'})
reg('causal.estimate', ca.estimate, {'protocol','rows'})

def raw_call(name, payload):
    if name=='causal.estimate': return ca.estimate(payload['protocol'], payload['rows'])
    return ENGINES[name][0](payload)

def validate(name, x):
    """Lightweight agent-facing schema guard; returns (ok, field, message/reason)."""
    if not isinstance(x, dict) or type(x) is not dict: return False,'$','mapping required'
    required=ENGINES[name][1]
    for k in sorted(required):
        if k not in x: return False,k,'missing field'
    # strict JSON-ish scalar checks and no bool-as-int
    def isint(v): return type(v) is int
    def isnum(v): return type(v) in (int,float) and math.isfinite(float(v))
    if name=='regret_matching.regret':
        p,s=x['payoffs'],x['steps']
        if type(p) is not list or not 1<=len(p)<=16: return False,'payoffs','expected list of 1-16 rows'
        if not isint(s) or not 1<=s<=10000: return False,'steps','int 1..10000 required'
        for i,row in enumerate(p):
            if type(row) is not list or not 1<=len(row)<=16 or len(row)!=len(p[0]): return False,f'payoffs[{i}]','rectangular rows of 1-16 numbers required'
            if any(not isnum(v) or abs(v)>1e9 for v in row): return False,f'payoffs[{i}]','finite numbers |x|<=1e9 required'
    elif name=='push_sum.push_sum':
        init,e,s=x['initial'],x['edges'],x['steps']
        if type(init) is not list or not 1<=len(init)<=128 or any(not isnum(v) or abs(v)>1e9 for v in init): return False,'initial','list 1..128 finite numbers |x|<=1e9 required'
        if not isint(s) or not 1<=s<=1000: return False,'steps','int 1..1000 required'
        if type(e) is not list or len(e)>4096: return False,'edges','list <=4096 pairs required'
        for i,edge in enumerate(e):
            if type(edge) is not list or len(edge)!=2 or any(not isint(v) or not 0<=v<len(init) for v in edge): return False,f'edges[{i}]','2 int node ids required'
    elif name=='ramsey.ramsey':
        n=x['nodes']
        if not isint(n) or not 3<=n<=6: return False,'nodes','int 3..6 required'
    elif name=='connectivity.graph':
        n,e,r=x['nodes'],x['edges'],x.get('removed',[])
        if not isint(n) or not 1<=n<=10000: return False,'nodes','int 1..10000 required'
        if type(e) is not list or len(e)>100000: return False,'edges','list <=100000 pairs required'
        if type(r) is not list or len(r)>10000: return False,'removed','list <=10000 ints required'
        for i,edge in enumerate(e):
            if type(edge) is not list or len(edge)!=2 or any(not isint(v) or not 0<=v<n for v in edge): return False,f'edges[{i}]','2 int node ids required'
        for i,v in enumerate(r):
            if not isint(v) or not 0<=v<n: return False,f'removed[{i}]','int node id required'
    elif name=='queue_mm1.queue':
        a,m=x['arrival_rate'],x['service_rate']
        if not isnum(a) or not 0<=a<=1e9: return False,'arrival_rate','finite 0..1e9 required'
        if not isnum(m) or not 1e-9<=m<=1e9: return False,'service_rate','finite 1e-9..1e9 required'
    elif name=='causal.estimate':
        p,rows=x['protocol'],x['rows']
        if type(p) is not dict: return False,'protocol','mapping required'
        if type(rows) is not list or not 1<=len(rows)<=10000: return False,'rows','list 1..10000 required'
        for i,row in enumerate(rows):
            if type(row) is not dict: return False,f'rows[{i}]','mapping required'
    return True,'$','ok'

ADAPTER_KEYS={'ok','result','error','engine'}
def adapter_call(name, payload):
    ok,field,msg=validate(name,payload)
    if not ok:
        return {'ok':False,'engine':name,'error':{'code':'SCHEMA_INVALID','field':field,'message':msg,'retryable':False}}
    try:
        res=raw_call(name, copy.deepcopy(payload))
        return {'ok':True,'engine':name,'result':res}
    except Exception as e:
        kind=type(e).__name__
        code='INPUT_INVALID' if kind=='ValueError' else 'INTERNAL_ERROR'
        return {'ok':False,'engine':name,'error':{'code':code,'field':'$','message':str(e)[:220],'retryable':kind!='ValueError','exception':kind}}

rng=random.Random(20261229)
probes=[]  # dict(engine, kind[valid/invalid], label, payload)
def add(eng,kind,label,payload): probes.append({'engine':eng,'kind':kind,'label':label,'payload':payload})

# ---- valid probes ----
for i in range(120):
    m=rng.randint(1,6); n=rng.randint(1,6); steps=rng.choice([1,2,5,20,100])
    mat=[[rng.randint(-9,9) if rng.random()<.7 else round(rng.uniform(-3,3),3) for _ in range(n)] for _ in range(m)]
    add('regret_matching.regret','valid',f'random_rect_{m}x{n}_{i}',{'payoffs':mat,'steps':steps})
add('regret_matching.regret','valid','1x1_zero',{'payoffs':[[0]],'steps':1})
add('regret_matching.regret','valid','16x16_small',{'payoffs':[[rng.randint(-2,2) for _ in range(16)] for _ in range(16)],'steps':50})
add('regret_matching.regret','valid','scale_1e9',{'payoffs':[[1e9,-1e9],[-1e9,1e9]],'steps':10})

for i in range(120):
    n=rng.randint(1,8); edges=[]
    for _ in range(rng.randint(0,min(20,n*n))):
        edges.append([rng.randrange(n),rng.randrange(n)])
    add('push_sum.push_sum','valid',f'random_{n}_{i}',{'initial':[rng.uniform(-5,5) for _ in range(n)],'edges':edges,'steps':rng.choice([1,2,5,20])})
add('push_sum.push_sum','valid','n1_no_edges',{'initial':[7],'edges':[],'steps':3})
add('push_sum.push_sum','valid','duplicate_edges',{'initial':[1,2],'edges':[[0,1],[0,1],[1,0]],'steps':5})
for n in (3,4,5,6):
    add('ramsey.ramsey','valid',f'nodes_{n}',{'nodes':n})
for i in range(120):
    n=rng.randint(1,20); edges=[]
    for _ in range(rng.randint(0,min(40,n*n))):
        edges.append([rng.randrange(n),rng.randrange(n)])
    removed=sorted(set(rng.randrange(n) for _ in range(rng.randint(0,min(4,n)))))
    payload={'nodes':n,'edges':edges}
    if rng.random()<.8: payload['removed']=removed
    add('connectivity.graph','valid',f'random_{n}_{i}',payload)
add('connectivity.graph','valid','n1_empty',{'nodes':1,'edges':[]})
add('connectivity.graph','valid','all_removed',{'nodes':3,'edges':[[0,1],[1,2]],'removed':[0,1,2]})
for i in range(120):
    if rng.random()<.3: a=rng.uniform(0,.99); m=a+ rng.choice([0.0001,0.01,0.5,1.0])
    else: a=rng.uniform(0,20); m=rng.uniform(1e-6,20)
    add('queue_mm1.queue','valid',f'random_{i}',{'arrival_rate':round(a,6),'service_rate':round(m,6) if m>=1e-9 else 1e-9})
add('queue_mm1.queue','valid','zero_arrival',{'arrival_rate':0,'service_rate':1})
add('queue_mm1.queue','valid','unstable_equal',{'arrival_rate':5,'service_rate':5})
add('queue_mm1.queue','valid','max_rates',{'arrival_rate':1e9,'service_rate':1e-9})

def valid_protocol(t='t',y='y',edges=None,adjust=None,assumptions=True):
    p={'treatment':t,'outcome':y,'estimand':'ATE','selection':'unselected',
       'confounders':[],'mediators':[],'colliders':[],'adjust':list(adjust or []),
       'observed':sorted({t,y,*list(adjust or [])}), 'edges':edges if edges is not None else [[t,y]]}
    for k in ('consistency','exchangeability','measurement','temporal_order','no_interference','positivity'):
        p[k]=assumptions
    return p
for i in range(60):
    rows=[]
    for _ in range(rng.randint(2,12)):
        t=rng.randint(0,1); rows.append({'t':t,'y':round(rng.uniform(-2,2),3)})
    rows += [{'t':0,'y':0.0},{'t':1,'y':1.0}]
    add('causal.estimate','valid',f'no_confounder_{i}',{'protocol':valid_protocol(),'rows':rows})
for i in range(60):
    # randomized small acyclic graph with unique edges; all nodes observed => schema-valid
    nodes=['t','y']+[f'x{j}' for j in range(rng.randint(0,2))]
    eset={('t','y')}
    for _ in range(rng.randint(0,4)):
        a=rng.randrange(len(nodes)); b=rng.randrange(len(nodes))
        if a<b: eset.add((nodes[a],nodes[b]))
        elif b<a: eset.add((nodes[b],nodes[a]))
    edges=[list(e) for e in sorted(eset)]
    p=valid_protocol(edges=edges); p['observed']=nodes
    rows=[]
    for _ in range(rng.randint(2,6)):
        t=rng.randint(0,1); rows.append({'t':t,'y':float(rng.randint(0,5))})
    rows += [{'t':0,'y':0.0},{'t':1,'y':1.0}]
    add('causal.estimate','valid',f'random_dag_{i}',{'protocol':p,'rows':rows})

# ---- invalid probes ----
def inv(eng,label,payload): add(eng,'invalid',label,payload)
for eng,(fn,keys) in ENGINES.items():
    inv(eng,'top_none',None); inv(eng,'top_list',[]); inv(eng,'missing_all',{})
    for k in sorted(keys):
        d=copy.deepcopy(next(p['payload'] for p in probes if p['engine']==eng and p['kind']=='valid'))
        d.pop(k,None); inv(eng,f'missing_{k}',d)
# engine-specific invalids
inv('regret_matching.regret','steps_zero',{'payoffs':[[1,2],[3,4]],'steps':0})
inv('regret_matching.regret','steps_bool',{'payoffs':[[1,2],[3,4]],'steps':True})
inv('regret_matching.regret','steps_10001',{'payoffs':[[1]],'steps':10001})
inv('regret_matching.regret','empty_matrix',{'payoffs':[],'steps':1})
inv('regret_matching.regret','ragged',{'payoffs':[[1,2],[3]],'steps':1})
inv('regret_matching.regret','bool_payoff',{'payoffs':[[True,2],[3,4]],'steps':1})
inv('regret_matching.regret','nan_payoff',{'payoffs':[[float('nan'),2],[3,4]],'steps':1})
inv('regret_matching.regret','too_wide',{'payoffs':[[1]*17],'steps':1})
inv('regret_matching.regret','too_many_rows',{'payoffs':[[1]]*17,'steps':1})
inv('regret_matching.regret','payoff_over_1e9',{'payoffs':[[1e9+1]],'steps':1})
inv('regret_matching.regret','tuple_row',{'payoffs':[(1,2)],'steps':1})
inv('push_sum.push_sum','steps_0',{'initial':[1,2],'edges':[[0,1]],'steps':0})
inv('push_sum.push_sum','steps_1001',{'initial':[1,2],'edges':[[0,1]],'steps':1001})
inv('push_sum.push_sum','edge_bad_type',{'initial':[1,2],'edges':[[0,2]],'steps':1})
inv('push_sum.push_sum','edge_tuple',{'initial':[1,2],'edges':[(0,1)],'steps':1})
inv('push_sum.push_sum','initial_empty',{'initial':[],'edges':[],'steps':1})
inv('push_sum.push_sum','initial_too_long',{'initial':[1]*129,'edges':[],'steps':1})
inv('push_sum.push_sum','initial_bool',{'initial':[True,1],'edges':[],'steps':1})
inv('push_sum.push_sum','initial_nan',{'initial':[float('nan')],'edges':[],'steps':1})
inv('push_sum.push_sum','edges_4097',{'initial':[1,2],'edges':[[0,1]]*4097,'steps':1})
inv('push_sum.push_sum','underflow_line',{'initial':[1,2],'edges':[[0,1]],'steps':1000})
inv('ramsey.ramsey','nodes_2',{'nodes':2})
inv('ramsey.ramsey','nodes_7',{'nodes':7})
inv('ramsey.ramsey','nodes_bool',{'nodes':True})
inv('ramsey.ramsey','nodes_str',{'nodes':'5'})
inv('ramsey.ramsey','nodes_float',{'nodes':5.0})
inv('connectivity.graph','nodes_0',{'nodes':0,'edges':[]})
inv('connectivity.graph','nodes_10001',{'nodes':10001,'edges':[]})
inv('connectivity.graph','removed_bad',{'nodes':2,'edges':[],'removed':[2]})
inv('connectivity.graph','edge_bad_node',{'nodes':2,'edges':[[0,2]]})
inv('connectivity.graph','edges_100001',{'nodes':2,'edges':[[0,1]]*100001})
inv('connectivity.graph','edge_tuple',{'nodes':2,'edges':[(0,1)]})
inv('connectivity.graph','bool_node',{'nodes':True,'edges':[]})
inv('queue_mm1.queue','service_too_small',{'arrival_rate':1,'service_rate':1e-10})
inv('queue_mm1.queue','arrival_negative',{'arrival_rate':-1,'service_rate':1})
inv('queue_mm1.queue','arrival_over',{'arrival_rate':1e9+1,'service_rate':1})
inv('queue_mm1.queue','nan_rate',{'arrival_rate':float('nan'),'service_rate':1})
inv('queue_mm1.queue','inf_rate',{'arrival_rate':float('inf'),'service_rate':1})
inv('queue_mm1.queue','bool_rate',{'arrival_rate':True,'service_rate':1})
inv('queue_mm1.queue','service_zero',{'arrival_rate':1,'service_rate':0})
inv('causal.estimate','bad_protocol',{'protocol':{},'rows':[{'t':0,'y':1}]})
inv('causal.estimate','empty_rows',{'protocol':valid_protocol(),'rows':[]})
inv('causal.estimate','rows_10001',{'protocol':valid_protocol(),'rows':[{'t':0,'y':1}]*10001})
inv('causal.estimate','row_bad_t',{'protocol':valid_protocol(),'rows':[{'t':2,'y':1}]})
inv('causal.estimate','row_bool_t',{'protocol':valid_protocol(),'rows':[{'t':True,'y':1}]})
inv('causal.estimate','row_missing_y',{'protocol':valid_protocol(),'rows':[{'t':0}]})
inv('causal.estimate','rows_tuple',{'protocol':valid_protocol(),'rows':[]})
# generate extra deterministic invalid probes to reach 1,200 total (180 each-ish)
inv_variants=[
 ('regret_matching.regret', lambda i: {'payoffs':[[1,2],[3]],'steps':1} if i%2 else {'payoffs':[[1]],'steps':0}),
 ('push_sum.push_sum', lambda i: {'initial':[1,2],'edges':[[2,0]],'steps':1} if i%2 else {'initial':[1,2],'edges':[[0,1]]*4097,'steps':1}),
 ('connectivity.graph', lambda i: {'nodes':3,'edges':[[3,0]],'removed':[]} if i%2 else {'nodes':3,'edges':[],'removed':[3]}),
 ('queue_mm1.queue', lambda i: {'arrival_rate':-1-i/100,'service_rate':1} if i%2 else {'arrival_rate':1,'service_rate':1e-12}),
 ('causal.estimate', lambda i: {'protocol':valid_protocol(),'rows':[{'t':2,'y':1}]} if i%2 else {'protocol':valid_protocol(),'rows':[{'t':0}]}),
]
i=0
while len(probes)<1200:
    eng,fn=inv_variants[i%len(inv_variants)]; inv(eng,f'grid_invalid_{i}',fn(i)); i+=1

results={'meta':{'repo':'DartLab-Genome','tag':'v0.1.0-preview','commit':'31a25e2','python':platform.python_version(),'probes':len(probes),'timestamp':'2026-12-29T00:00:00Z','seed':20261229},'engines':{},'adapter':{}}
raw_stats={}
adapter_stats={}
determinism_fail=0; mutation_fail=0; error_msg_with_field=0; error_exc_types={}; non_valueerror_labels=[]
for eng,(fn,_) in ENGINES.items():
    raw_stats[eng]={'valid_ok':0,'valid_reject':0,'invalid_reject':0,'invalid_accept':0,'errors':0}
    adapter_stats[eng]={'valid_pass':0,'valid_fail':0,'invalid_reject_structured':0,'invalid_accept':0}
# evaluate up to 1200 probes; note valid probes count ~? we generated ~? ensure total =1200
for p in probes:
    eng=p['engine']; fn=ENGINES[eng][0]; payload=p['payload']
    raw_ok=False; err=None; res1=res2=None
    try:
        res1=raw_call(eng,copy.deepcopy(payload)); raw_ok=True
        try: res2=raw_call(eng,copy.deepcopy(payload))
        except Exception: res2=None
        if res2 is None or json.dumps(res1,sort_keys=True,default=str)!=json.dumps(res2,sort_keys=True,default=str): determinism_fail+=1
    except Exception as e:
        err=e; error_exc_types[type(e).__name__]=error_exc_types.get(type(e).__name__,0)+1
        if type(e).__name__!='ValueError': non_valueerror_labels.append((p['engine'],p['label'],type(e).__name__,str(e)[:80]))
        if re.search(r'(payoff|steps|edge|initial|nodes|removed|arrival|service|protocol|row|treatment|outcome|adjust|assumption)', str(e), re.I): error_msg_with_field+=1
    # mutation check only once per unique valid payload maybe
    if p['kind']=='valid':
        payload_before=json.dumps(payload,sort_keys=True,default=str)
        try: raw_call(eng,payload)
        except Exception: pass
        if json.dumps(payload,sort_keys=True,default=str)!=payload_before: mutation_fail+=1
    st=raw_stats[eng]
    if p['kind']=='valid':
        if raw_ok: st['valid_ok']+=1
        else: st['valid_reject']+=1
    else:
        if raw_ok: st['invalid_accept']+=1
        else: st['invalid_reject']+=1
    # adapter
    ar=adapter_call(eng,payload); ast=adapter_stats[eng]
    if p['kind']=='valid':
        if ar['ok']: ast['valid_pass']+=1
        else: ast['valid_fail']+=1
    else:
        if not ar['ok'] and isinstance(ar.get('error'),dict): ast['invalid_reject_structured']+=1
        else: ast['invalid_accept']+=1
for eng in ENGINES:
    st=raw_stats[eng]; ast=adapter_stats[eng]
    nvalid=st['valid_ok']+st['valid_reject']; ninvalid=st['invalid_reject']+st['invalid_accept']
    results['engines'][eng]={'valid_probes':nvalid,'valid_accepted_raw':st['valid_ok'],'valid_rejected_raw':st['valid_reject'],'invalid_probes':ninvalid,'invalid_rejected_raw':st['invalid_reject'],'invalid_silently_accepted_raw':st['invalid_accept']}
    results['adapter'][eng]={'valid_passed':ast['valid_pass'],'valid_failed':ast['valid_fail'],'invalid_rejected_structured':ast['invalid_reject_structured'],'invalid_accepted':ast['invalid_accept']}
results['non_valueerror_labels']=non_valueerror_labels
results['meta'].update({'valid_total':sum(v['valid_probes'] for v in results['engines'].values()),'invalid_total':sum(v['invalid_probes'] for v in results['engines'].values()),'determinism_mismatches':determinism_fail,'input_mutations':mutation_fail,'raw_exception_types':error_exc_types,'raw_error_messages_with_field_name':error_msg_with_field})
# special isolated-node causal probe (documented integration blocker)
p0=valid_protocol(edges=[])
c=ca.identify(p0)
results['special_probes']={'causal_no_edges_valid_protocol':{'protocol':p0,'identify':c},
 'causal_direct_effect_protocol':{'identify':ca.identify(valid_protocol())}}
out=Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).resolve().parent/'results.json'; out.write_text(json.dumps(results,indent=1))
print(json.dumps(results['meta'],indent=1)); print(json.dumps(results['engines'],indent=1)); print(json.dumps(results['adapter'],indent=1)); print('special',results['special_probes'])
