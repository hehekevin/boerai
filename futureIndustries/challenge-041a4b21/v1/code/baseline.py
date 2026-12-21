"""Frozen three-start adjacent-order search, with all steps/orders and shot allocation.
This is a task adaptation, not a reproduction of a paper's numerical results.
The default reproduction record includes diagnostics; --submission-output writes
the separate, closed-schema baseline.json required by the grader.
"""
import argparse,json,time
from pathlib import Path
import numpy as np
if __package__:
    from .model import CONFIG,moments,row,allocate
else:
    from model import CONFIG,moments,row,allocate

def run():
    start=time.perf_counter();cpu_start=time.process_time();calls=0;cache={};runs=[];panel=[]
    ids=[a['id'] for a in CONFIG['hamiltonian']]
    for inst in CONFIG['instances']:
        def get(order,perm,steps):
            nonlocal calls
            key=(order,tuple(perm),steps)
            if key not in cache:cache[key]=moments(inst,order,perm,steps);calls+=1
            return cache[key]
        cache={}
        for budget in CONFIG['budgets']:
            def candidate(order,perm,steps,equal=False):
                m=get(order,perm,steps)
                shots=allocate(m['group_variances'],m['cost_per_shot'],budget,equal)
                return row(inst,budget,order,perm,steps,shots,m)
            fixed=candidate(1,ids,4,True)
            standard=min((candidate(o,ids,r) for o in (1,2) for r in range(1,13)),key=lambda a:a['metrics']['mse'])
            pool=[fixed,standard];trial_records=[]
            for seed in CONFIG['baseline_seeds']:
                perm=np.random.default_rng(seed).permutation(ids).tolist()
                current=min((candidate(o,perm,r) for o in (1,2) for r in range(1,13)),key=lambda a:a['metrics']['mse'])
                # One full best-improvement adjacent-swap pass; fixed bound prevents exhaustive search.
                neighbors=[]
                for k in range(len(perm)-1):
                    newperm=perm.copy();newperm[k:k+2]=newperm[k:k+2][::-1]
                    neighbors.extend(candidate(o,newperm,r) for o in (1,2) for r in range(1,13))
                current=min([current]+neighbors,key=lambda a:(round(a['metrics']['mse'],15),a['order'],a['steps'],a['permutation']))
                pool.append(current);trial_records.append({'seed':seed,'mse':current['metrics']['mse'],'order':current['order'],'steps':current['steps'],'permutation':current['permutation']})
            rng=np.random.default_rng(CONFIG['baseline_random_seed'])
            for _ in range(CONFIG['baseline_random_permutations']):
                perm=rng.permutation(ids).tolist()
                pool.extend(candidate(o,perm,r) for o in (1,2) for r in range(1,13))
            best=min(pool,key=lambda a:(round(a['metrics']['mse'],15),a['order'],a['steps'],a['permutation']))
            runs.append(best);panel.append({'instance_id':inst['id'],'budget':budget,'fixed_equal_mse':fixed['metrics']['mse'],
                'canonical_tuned_mse':standard['metrics']['mse'],'three_start_trials':trial_records,'selected_mse':best['metrics']['mse']})
    return {'schema_version':'trotter-baseline-v1','runs':runs,'panel':panel,
            'resources':{'unique_circuit_evaluations':calls,'elapsed_seconds':time.perf_counter()-start,
            'cpu_seconds':time.process_time()-cpu_start,'numpy':np.__version__,
            'timing_scope':'run() search and row construction; excludes imports and JSON file writes',
            'elapsed_seconds_clock':'time.perf_counter wall-clock seconds, including waits',
            'cpu_seconds_clock':'time.process_time current-process user+system CPU seconds; excludes child processes',
            'algorithm':'3 PCG64 starts + one adjacent best-improvement pass + seed101 32 random permutations, all orders/steps, continuous-Neyman rounding+greedy integer fill'}}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',default='baseline-reproduction.json',
                   help='full reproduction record (runs, panel, resources); not a submission artifact')
    p.add_argument('--submission-output',
                   help='also write the closed-schema baseline artifact (schema_version and runs only)')
    a=p.parse_args()
    if a.submission_output and Path(a.output).resolve()==Path(a.submission_output).resolve():
        p.error('--output and --submission-output must be different paths')
    result=run();Path(a.output).parent.mkdir(parents=True,exist_ok=True)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    if a.submission_output:
        submission={'schema_version':result['schema_version'],'runs':result['runs']}
        Path(a.submission_output).parent.mkdir(parents=True,exist_ok=True)
        Path(a.submission_output).write_text(json.dumps(submission,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({'output':a.output,'submission_output':a.submission_output,'resources':result['resources']},ensure_ascii=False))
