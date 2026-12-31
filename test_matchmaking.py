
"""Air RB solver regression suite. No game connection, OCR or audio needed."""
import random
from br_monitor import bracket, consensus_board, simultaneous_counts, voice_key

def run():
    # One verified high/low edge proves the match limit.
    assert bracket(38,[41]) == (41,41)
    assert bracket(38,[35]) == (38,38)
    assert bracket(38,[39]) == (39,41)
    # Duplicate teammates count, including five at the candidate maximum.
    assert bracket(38,[38]*4+[36]) == (38,39)
    assert bracket(38,[38]*5+[36]) == (39,39)
    assert bracket(38,[39]*5+[37]) == (40,40)
    assert bracket(38,[40]*5+[38]) == (41,41)
    assert bracket(38,[38]*5+[36],{38:4}) == (38,39)
    assert bracket(38,[41]*5) is None
    assert bracket(45,[46]) == (46,46)
    assert bracket(46,[46]*5) == (46,46)
    assert voice_key(38,bracket(38,[41]*5)) == "unknown"
    # Both independent frames must support the five simultaneous rows.
    def rows(ticks,side=0):
        return [("fixed",t,(side,100+30*i,20),"fixture") for i,t in enumerate(ticks)]
    class CatalogFixture:
        def possible_fixed(self,name):return set()
    frame=rows([38]*5+[36])
    trusted,n=consensus_board([frame,frame],38,CatalogFixture())
    assert len(trusted)==6 and n==6
    assert bracket(38,[v[1] for v in trusted],simultaneous_counts([frame,frame],trusted))==(39,39)
    assert simultaneous_counts([frame,frame[:4]],trusted)[38]==4
    a=rows([38]*4,0);b=rows([38]*4,1)
    assert simultaneous_counts([a+b,a+b],a+b)[38]==4
    # In every legal generated match the true overall top BR must remain
    # in the inferred range, even if some or most team rows are missing.
    rand=random.Random(123)
    for _ in range(20_000):
        top=rand.randint(3,46)
        own=rand.randint(max(3,top-3),top)
        team=[own];maxcount=int(own==top)
        for _ in range(rand.randint(5,15)):
            options=[x for x in range(max(3,top-3),top+1) if x!=top or top==46 or maxcount<4]
            if not options:break
            t=rand.choice(options);team.append(t);maxcount+=int(t==top)
        observed=[x for x in team if rand.random()<0.65]
        if not observed:continue
        bounds=bracket(own,observed)
        assert bounds is not None and bounds[0]<=top<=bounds[1],(own,top,observed,bounds)
    print("PASS: 20,000 simulated legal matchups, duplicate row counts and partial/unknown results.")

if __name__=="__main__":run()
