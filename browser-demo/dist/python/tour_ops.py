"""TourOps recovery optimizer. Synthetic tour manifests and manager-supplied risk data."""
from datetime import datetime,timedelta
from pathlib import Path
from collections import defaultdict
import json,argparse
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
ROOT=Path(__file__).resolve().parent

def time(v):
    d=datetime.fromisoformat(v)
    if d.tzinfo is None or d.utcoffset() is None:raise ValueError('timezone required')
    return d

def travel(data,a,b):
    if a==b:return 0
    t=data['travel_minutes'].get(a,{}).get(b)
    if t is None:return None
    if type(t) is not int or t<0:raise ValueError('invalid travel time')
    return t

def feasible_pair(data,a,b):
    if a['guide']!=b['guide']:return True
    if time(a['start'])>time(b['start']):a,b=b,a
    t=travel(data,a['end_location'],b['start_location'])
    return t is not None and time(a['end'])+timedelta(minutes=t+data['handover_buffer_minutes'])<=time(b['start'])

def solve(data,absent=(),blocked=(),strategy='continuity'):
    """Lexicographic solve: maximize bookings served, people served, continuity, then travel overhead.
    Unapproved itinerary changes are reported separately and never treated as confirmed.
    """
    guides={g['id']:g for g in data['guides']}; bookings={b['id']:b for b in data['bookings']}
    if len(guides)!=len(data['guides']) or len(bookings)!=len(data['bookings']):raise ValueError('duplicate IDs')
    if not set(absent)<=guides.keys():raise ValueError('unknown guide')
    if type(data['handover_buffer_minutes']) is not int or data['handover_buffer_minutes']<0:raise ValueError('invalid buffer')
    options=[];pending=[];rejections=defaultdict(list)
    for bid,b in bookings.items():
        if type(b['party']) is not int or b['party']<=0:raise ValueError('invalid party size')
        if b['original_guide'] not in guides:raise ValueError('unknown original guide')
        variants=b['variants']
        if len({v['id'] for v in variants})!=len(variants) or sum(v['id']==b['original_variant'] for v in variants)!=1:raise ValueError('invalid variant IDs')
        for v in variants:
            if time(v['end'])<=time(v['start']):raise ValueError('invalid itinerary interval')
            if v['id'] in b.get('invalid_variants',[]):
                rejections[bid].append(v['id']+': activity window or reservation conflict');continue
            if b.get('not_before') and time(v['start'])<time(b['not_before']):
                rejections[bid].append(v['id']+': planned start already passed or customer not ready');continue
            if set(v['risk_tags']) & set(blocked):
                rejections[bid].append(v['id']+': disrupted by advisory');continue
            changed=v['id']!=b['original_variant']
            for gid,g in guides.items():
                reason=None
                if gid in absent or gid in b.get('excluded_guides',[]):reason='absent'
                elif b.get('required_guide') and gid!=b['required_guide']:reason='guide already arrived'
                elif gid in b.get('guide_ready_after',{}) and time(v['start'])<time(b['guide_ready_after'][gid]):reason='guide ETA beyond start'
                elif b['language'] not in g['languages']:reason='language'
                elif b['party']>min(g['capacity'],v['capacity']):reason='capacity'
                elif v['qualification'] not in g['qualifications']:reason='qualification'
                if reason:rejections[bid].append(f"{v['id']}/{gid}: {reason}");continue
                # Guide must have reachable route from declared start location and return to end location within available interval.
                window_ok=False;overhead=[]
                for w in g['availability']:
                    before=travel(data,w['start_location'],v['start_location']);after=travel(data,v['end_location'],w['end_location'])
                    if before is not None and after is not None and time(w['start'])+timedelta(minutes=before)<=time(v['start']) and time(v['end'])+timedelta(minutes=after)<=time(w['end']):
                        window_ok=True;overhead.append(before+after)
                if not window_ok:rejections[bid].append(f"{v['id']}/{gid}: availability or route");continue
                a={**v,'booking':bid,'guide':gid,'party':b['party'],'language':b['language'],'itinerary_changed':changed,'guide_changed':gid!=b['original_guide'],'overhead':min(overhead)}
                if any(not feasible_pair(data,a,fixed) for fixed in data.get('fixed_assignments',[])):
                    rejections[bid].append(f"{v['id']}/{gid}: active or completed tour and travel conflict");continue
                a['delay_minutes']=max(0,int((time(v['start'])-time(next(x for x in b['variants'] if x['id']==b['original_variant'])['start'])).total_seconds()/60))
                a['estimated_extra_cost']=int(g.get('replacement_cost',0) if a['guide_changed'] else 0)+int(v.get('extra_cost',0))
                # Consent must be for a specific booking/variant, not an arbitrary blanket approval.
                consented_variants=data.get('approved_variants',{}).get(bid,[])
                if changed and v['id'] not in consented_variants:
                    pending.append(a)
                else:options.append(a)
    def optimize(candidates):
        N=len(candidates);ids=list(bookings);n=N+len(ids);rows=[];lo=[];hi=[]
        def add(terms,l,h):rows.append(terms);lo.append(l);hi.append(h)
        for j,bid in enumerate(ids):add([(i,1) for i,a in enumerate(candidates) if a['booking']==bid]+[(N+j,1)],1,1)
        for i,a in enumerate(candidates):
            for j in range(i):
                b=candidates[j]
                if a['booking']!=b['booking'] and not feasible_pair(data,a,b):add([(i,1),(j,1)],0,1)
        def run(c):
            ri=[];ci=[];vs=[]
            for r,terms in enumerate(rows):
                for i,v in terms:ri.append(r);ci.append(i);vs.append(v)
            matrix=coo_matrix((vs,(ri,ci)),shape=(len(rows),n)).tocsc()
            sol=milp(c,integrality=np.ones(n),bounds=Bounds(np.zeros(n),np.ones(n)),constraints=LinearConstraint(matrix,lo,hi),options={'time_limit':10,'mip_rel_gap':0})
            if not sol.success:raise RuntimeError('optimal recovery not proven')
            return np.rint(sol.x).astype(int)
        if not ids:return [],[]
        dimensions={k:[fn(a) for a in candidates]+[0]*len(ids) for k,fn in {'itinerary':lambda a:int(a['itinerary_changed']),'guide':lambda a:int(a['guide_changed']),'delay':lambda a:a['delay_minutes'],'cost':lambda a:a['estimated_extra_cost']}.items()}
        order={'continuity':['itinerary','guide','delay','cost'],'speed':['delay','itinerary','guide','cost'],'cost':['cost','delay','itinerary','guide']}[strategy]
        for obj in [[0]*N+[1]*len(ids),[0]*N+[bookings[b]['party'] for b in ids]]+[dimensions[k] for k in order]:
            c=np.array(obj,float);x=run(c);value=int(c@x);add([(i,v) for i,v in enumerate(c) if v],value,value)
        # Tie-breaker using per-tour travel friction proxy; not a full route length calculation.
        x=run(np.array([a['overhead'] for a in candidates]+[0]*len(ids),float))
        chosen=[a for i,a in enumerate(candidates) if x[i]];unserved=[bid for j,bid in enumerate(ids) if x[N+j]]
        assert len({a['booking'] for a in chosen})==len(chosen)
        assert all(feasible_pair(data,a,b) for i,a in enumerate(chosen) for b in chosen[:i])
        return sorted(chosen,key=lambda a:(a['start'],a['booking'])),unserved
    selected,gaps=optimize(options)
    proposed,proposal_gaps=optimize(options+pending)
    conditional=[a for a in proposed if a in pending]
    impact={'bookings_served':len(selected),'total_bookings':len(bookings),'guests_served':sum(a['party'] for a in selected),'total_guests':sum(b['party'] for b in bookings.values()),'guide_changes':sum(a['guide_changed'] for a in selected),'itinerary_changes':sum(a['itinerary_changed'] for a in selected),'total_delay_minutes':sum(a['delay_minutes'] for a in selected),'estimated_extra_cost':sum(a['estimated_extra_cost'] for a in selected)}
    tasks=[]
    for a in selected:
        if a['guide_changed']:tasks.append({'booking':a['booking'],'action':'Confirm replacement guide and brief handover','guide':a['guide']})
        if a['itinerary_changed']:tasks.append({'booking':a['booking'],'action':'Confirm approved itinerary and send updated details manually','variant':a['id']})
    for a in conditional:tasks.append({'booking':a['booking'],'action':'Obtain customer consent to specific alternative; not confirmed','variant':a['id'],'guide':a['guide']})
    for b in gaps:tasks.append({'booking':b,'action':'Unresolved: dispatcher must contact customer or arrange support'})
    return {'impact':impact,'assignments':selected,'unserved':gaps,'conditional_plan':proposed,'conditional_unserved':proposal_gaps,'consent_required':conditional,'tasks':tasks,'rejection_evidence':dict(rejections),'assumptions':['Travel times and risk advisories are manually supplied; missing routes are rejected.','No booking is updated externally; manager must confirm handover.','Consent-free plan is primary; conditional plan is not confirmed.']}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('file',nargs='?',default=ROOT/'examples/tours.json');ap.add_argument('--absent',nargs='*',default=[]);ap.add_argument('--blocked',nargs='*',default=[]);ap.add_argument('--approve',action='append',default=[],help='booking:variant (recorded customer permission)');args=ap.parse_args()
    data=json.loads(Path(args.file).read_text())
    for val in args.approve:
        b,v=val.split(':',1);data.setdefault('approved_variants',{}).setdefault(b,[]).append(v)
    print(json.dumps(solve(data,args.absent,args.blocked),indent=2))
