"""Event-led operational recovery. Fictional demo; no live booking/transport integrations."""
from copy import deepcopy
from datetime import timedelta
from tour_ops import time, solve, travel

EVENTS={'guide_ready','guide_departed','guide_arrived','guide_delayed','guide_absent','customer_arrived','customer_delayed','customer_no_show','started','finished','overrun','contact_attempt'}
def base_variant(b):return next(v for v in b['variants'] if v['id']==b['original_variant'])
def booking_state(state,bid):
    return state.setdefault('live',{}).setdefault(bid,{'events':[]})
def event(state,p):
    bookings={b['id']:b for b in state['data']['bookings']};bid=p['booking'];b=bookings[bid];l=booking_state(state,bid)
    kind=p['event'];at=time(p['at'])
    if kind not in EVENTS:raise ValueError('unknown event')
    if l['events'] and at<time(l['events'][-1]['at']):raise ValueError('event precedes last record')
    if kind in ('customer_no_show','guide_absent','contact_attempt') and not p.get('evidence','').strip():raise ValueError('record contact or confirmation evidence')
    if l.get('finished') or l.get('customer_no_show'):raise ValueError('booking is closed')
    if l.get('started') and kind not in ('finished','overrun','contact_attempt'):raise ValueError('tour already started')
    if kind in ('guide_delayed','customer_delayed','overrun'):
        eta=time(p['eta'])
        if eta<=at:raise ValueError('ETA must follow observation')
        if kind=='overrun' and not l.get('started'):raise ValueError('tour has not started')
    if kind in ('guide_ready','guide_departed','guide_arrived','guide_delayed','guide_absent','started'):
        guide=p.get('guide',b['original_guide'])
        if guide not in {g['id'] for g in state['data']['guides']}:raise ValueError('unknown guide')
        if kind=='started':
            if not l.get('customer_arrived') or l.get('arrived_guide')!=guide:raise ValueError('confirm customer and assigned guide arrival before starting')
            if at<time(l['customer_arrived']) or at<time(l['guide_arrived']):raise ValueError('start before arrival')
            # Start must reference a current, published assignment; default original if no plan was published.
            published=state.get('published')
            if published:
                if published.get('stale'):raise ValueError('published plan stale; replan before starting')
                a=next((a for a in published['plan']['assignments'] if a['booking']==bid),None)
                if not a or a['guide']!=guide:raise ValueError('guide not in approved plan')
            else:
                if guide!=b['original_guide']:raise ValueError('publish reassignment before starting')
                a={**base_variant(b),'guide':guide}
            l['actual_variant']=deepcopy(a);l['started']=at.isoformat();l['actual_guide']=guide
        elif kind=='guide_arrived':
            l['guide_arrived']=at.isoformat();l['arrived_guide']=guide;l.pop('guide_eta',None);l.pop('absent_guide',None)
        elif kind=='guide_delayed':
            l['guide_eta']=p['eta'];l['delayed_guide']=guide
        elif kind=='guide_absent':l['absent_guide']=guide
        else:l[kind]=at.isoformat();l['reported_guide']=guide
    elif kind=='customer_arrived':l['customer_arrived']=at.isoformat();l.pop('customer_eta',None)
    elif kind=='customer_delayed':l['customer_eta']=p['eta']
    elif kind=='customer_no_show':
        if l.get('customer_arrived'):raise ValueError('customer already arrived')
        if at<time(base_variant(b)['start'])+timedelta(minutes=b.get('wait_minutes',15)):raise ValueError('waiting policy not elapsed')
        l['customer_no_show']=at.isoformat()
    elif kind=='overrun':l['expected_end']=p['eta']
    elif kind=='finished':
        if not l.get('started') or at<time(l['started']):raise ValueError('tour not started')
        l['finished']=at.isoformat()
    l['events'].append({**p,'at':at.isoformat()})

def activities_ok(v):
    """Check ordered, fixed-duration timed activities, opening windows and capacity."""
    prev=time(v['start'])
    for a in v.get('activities',[]):
        start=time(a['start']);end=time(a['end'])
        if start<prev or end<=start or start<time(a['opens']) or end>time(a['closes']) or end>time(v['end']):return False
        prev=end
    return True
def shifted(v,start):
    delta=time(start)-time(v['start'])
    if delta.total_seconds()<0:return None
    w=deepcopy(v)
    w['id']=v['id']+'@'+time(start).strftime('%Y%m%dT%H%M%z')
    w['start']=time(start).isoformat();w['end']=(time(v['end'])+delta).isoformat()
    for a in w.get('activities',[]):
        if a.get('fixed_reservation') and delta:return None
        for k in ('start','end'):a[k]=(time(a[k])+delta).isoformat()
    return w if activities_ok(w) else None

def live_snapshot(state,clock):
    data=deepcopy(state['data']);now=time(clock);live=state.get('live',{});alerts=[];closed=[];running=[];affected=[];fixed=[]
    original={b['id']:b for b in data['bookings']}
    remaining=[]
    for b in data['bookings']:
        bid=b['id'];l=live.get(bid,{});v=base_variant(b);start=time(v['start'])
        if l.get('customer_no_show'):
            closed.append({'booking':bid,'status':'customer no-show','party':b['party']});continue
        if l.get('started'):
            a=l['actual_variant'];actual_start=time(l['started']);end=time(l.get('finished') or l.get('expected_end') or (actual_start+(time(a['end'])-time(a['start']))).isoformat())
            # Never release an unfinished guide at an already elapsed predicted end.
            if not l.get('finished') and end<=now:
                end=now+timedelta(minutes=15);alerts.append({'booking':bid,'message':'Tour finish overdue; guide held for review.'})
            fixed.append({'guide':l['actual_guide'],'start':actual_start.isoformat(),'end':end.isoformat(),'start_location':a['start_location'],'end_location':a['end_location']})
            (closed if l.get('finished') else running).append({'booking':bid,'status':'finished' if l.get('finished') else 'in progress','guide':l['actual_guide'],'party':b['party'],'end':end.isoformat()})
            continue
        if now>=start-timedelta(minutes=60) and not any(l.get(k) for k in ('guide_ready','guide_departed','guide_arrived','guide_eta','absent_guide')):alerts.append({'booking':bid,'message':'Guide readiness check overdue; contact guide, do not assume absence.'})
        if now>=start-timedelta(minutes=30) and not any(l.get(k) for k in ('guide_departed','guide_arrived','guide_eta','absent_guide')):alerts.append({'booking':bid,'message':'Departure confirmation overdue.'})
        if now>=start and not l.get('guide_arrived'):alerts.append({'booking':bid,'message':'Guide arrival unconfirmed; verify status.'})
        if now>=start+timedelta(minutes=b.get('wait_minutes',15)) and not l.get('customer_arrived'):alerts.append({'booking':bid,'message':'Customer waiting threshold elapsed; contact before recording no-show.'})
        if l.get('arrived_guide'):b['required_guide']=l['arrived_guide']
        for saved in state.get('approved_generated',{}).get(bid,{}).values():
            if saved['id'] not in {x['id'] for x in b['variants']}:b['variants'].append(deepcopy(saved))
        if l.get('absent_guide'):b['excluded_guides']=[l['absent_guide']];affected.append(bid)
        if l.get('guide_eta'):
            b['guide_ready_after']={l['delayed_guide']:l['guide_eta']};affected.append(bid)
        customer_eta=time(l['customer_eta']) if l.get('customer_eta') else None
        if customer_eta:affected.append(bid)
        earliest=max(now,customer_eta or now)
        # Generate delayed alternatives in 15-min increments, bounded by declared delay policy.
        for variant in list(b['variants']):
            base=time(variant['start']);maximum=base+timedelta(minutes=b.get('max_delay_minutes',60))
            first=max(base,earliest)
            for step in range(0,61,15):
                t=first+timedelta(minutes=step)
                if t<=base or t>maximum:continue
                w=shifted(variant,t.isoformat())
                if w and w['id'] not in {x['id'] for x in b['variants']}:b['variants'].append(w)
        b['not_before']=earliest.isoformat()
        # Preserve the original ID for continuity accounting, but exclude invalid activity windows.
        b['invalid_variants']=[v['id'] for v in b['variants'] if not activities_ok(v)]
        remaining.append(b)
    data['bookings']=remaining;data['fixed_assignments']=fixed
    for b in remaining:
        v=base_variant(b)
        for a in fixed:
            if a['guide']==b['original_guide']:
                t=travel(data,a['end_location'],v['start_location'])
                if time(a['start'])<=time(v['start']) and (t is None or time(a['end'])+timedelta(minutes=(t or 0)+data['handover_buffer_minutes'])>time(v['start'])):
                    affected.append(b['id']);alerts.append({'booking':b['id'],'message':'Cascading conflict: previous tour plus travel/handover overlaps planned start.'})
    return data,{'clock':clock,'alerts':alerts,'closed':closed,'running':running,'affected':sorted(set(affected))}

def recover(state,clock):
    data,ops=live_snapshot(state,clock)
    result=solve(data,state['absent'],state['blocked'])
    ops['metrics']={'open_bookings':len(data['bookings']),'running_bookings':len(ops['running']),'closed_bookings':len(ops['closed']),'alerts':len(ops['alerts']),'affected_bookings':len(ops['affected']),'customer_no_shows':sum(x['status']=='customer no-show' for x in ops['closed'])}
    result['operations']=ops
    options=[]
    for mode in ('speed','cost'):
        alt=solve(data,state['absent'],state['blocked'],mode)
        options.append({'mode':mode,'impact':alt['impact'],'assignments':alt['assignments'],'unserved':alt['unserved'],'conditional_plan':alt['conditional_plan'],'conditional_unserved':alt['conditional_unserved'],'consent_required':alt['consent_required'],'tasks':alt['tasks']})
    result['strategies']=options
    result['available_variants']={b['id']:b['variants'] for b in data['bookings']}

    return result
