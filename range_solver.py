"""Conservative Air RB matchmaker feasibility solver.

Only public aircraft BR ranges and repeated, manually opened scoreboard
observations are used. A range is a superset, not a guessed loadout.
"""
from collections import Counter

def stable_evidence(snapshots,catalog):
    groups=[]
    for frame,board in enumerate(snapshots):
        for kind,tick,anchor,name in board:
            if kind not in ("fixed","custom","ambiguous"):continue
            opts=frozenset(catalog.possible_ratings(name))
            if not opts:continue
            if kind=="fixed" and opts!=frozenset((tick,)):continue
            side,y,h=anchor
            matching=[g for g in groups if g[0]==side and abs(g[1]-y)<=max(6,min(11,min(g[2],h)*.55)) and frame not in g[3]]
            if matching:g=min(matching,key=lambda v:abs(v[1]-y))
            else:g=[side,y,h,{}];groups.append(g)
            g[3][frame]=(opts,kind)
    evidence=[]
    for side,y,h,votes in groups:
        if len(votes)<2:continue
        ranges=[v[0] for v in votes.values()]
        # A partial prefix and a complete scan often produce overlapping
        # domains. Keep their union, never narrow from an uncertain OCR read.
        # Disjoint one-off readings with no repeat are not reliable evidence.
        if not any(a&b for i,a in enumerate(ranges) for b in ranges[i+1:]):continue
        options=frozenset().union(*ranges)
        kinds={v[1] for v in votes.values()}
        evidence.append((side,options,frozenset(votes),"custom" if "custom" in kinds else "ambiguous" if len(options)>1 else "fixed"))
    return evidence

def feasible_pairs(own_options,evidence,ceiling=46,*,allow_lower=False,apply_cap=True):
    """Return all possible (own BR tick, lobby max tick) pairs.

    Each candidate must accommodate every observed domain within the 1.0
    spread. Four-top-player constraint is used only when at least five
    rows are forced to that top, in two actual simultaneous captures on
    ONE team. Missing aircraft and non-disclosed loadouts stay possible.
    """
    pairs=[]
    for own in sorted(set(own_options)):
        if not 3<=own<=ceiling:continue
        for top in range(own,min(own+3,ceiling)+1):
            forced=Counter()
            compatible=True
            for side,options,frames,_ in evidence:
                allowed={v for v in options if (allow_lower or top-3<=v) and v<=top}
                if not allowed:
                    compatible=False;break
                if allowed=={top}:
                    for frame in frames:forced[(side,frame)]+=1
            if not compatible:continue
            if apply_cap and top!=ceiling:
                teams={side for side,_ in forced}
                if any(sum(n>4 for (s,_),n in forced.items() if s==side)>=2 for side in teams):continue
            pairs.append((own,top))
    return pairs

def bounds(values):
    values=list(values)
    return (min(values),max(values)) if values else None


def solve(own_options,evidence,ceiling=46):
    # The normal 1.0 bracket describes matchmaker ratings. A teammate
    # queued with a higher-BR squad may actually fly a lower-BR aircraft.
    # Do not let that exceptional low observation destroy the entire scan.
    if not own_options or not evidence:return [],"insufficient"
    strict=feasible_pairs(own_options,evidence,ceiling)
    if strict:return strict,"normal"
    lower=feasible_pairs(own_options,evidence,ceiling,allow_lower=True)
    if lower:return lower,"possible_squad"
    # If only the four-player limit conflicts, keep the full range allowed
    # by the observed upper BR bounds. Mark this explicitly as provisional.
    loose=feasible_pairs(own_options,evidence,ceiling,allow_lower=True,apply_cap=False)
    if loose:return loose,"cap_conflict"
    # Never discard a possible higher-BR plane just to invent a result.
    return [],"high_conflict"

def constrained_observed_max(own_options,evidence,pairs,method):
    if not pairs:return observed_max(own_options,evidence)
    observations=[]
    for own,top in pairs:
        domains=[{own}]
        for _,opts,_,_ in evidence:
            allowed={v for v in opts if v<=top and (method!="normal" or v>=top-3)}
            if allowed:domains.append(allowed)
        observations.append((max(min(d) for d in domains),max(max(d) for d in domains)))
    return min(x[0] for x in observations),max(x[1] for x in observations)

def observed_max(own_options,evidence):
    domains=[set(own_options)]+[set(opts) for _,opts,_,_ in evidence]
    domains=[d for d in domains if d]
    if not domains:return None
    return max(min(d) for d in domains),max(max(d) for d in domains)

def rating_diagnostics(evidence):
    # Persist only BR domains and frame support counts, not player names
    # or screenshots. This lets a subsequent real conflict be diagnosed.
    return [{"side":side,"ratings":sorted(opts),"frames":len(frames),"kind":kind}
            for side,opts,frames,kind in evidence]
