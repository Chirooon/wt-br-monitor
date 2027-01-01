"""Regression suite for the manual-scoreboard BR monitor."""
import random,unittest
from board_catalog import Catalog
from range_solver import *
from br_monitor import voice_key, tier_text
def row(*opts,side=0,frames=(0,1,2),kind=None):
    return side,frozenset(opts),frozenset(frames),kind or ("fixed" if len(opts)==1 else "ambiguous")
class Reliability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cat=Catalog()
    def test_explicit_prefixes(self):
        for name in ("Spitfire LF...","Spitfire LF"+chr(8230),"Spitfire LF"+chr(8222)+".","F-16..."):
            self.assertTrue(self.cat.possible_ratings(name),ascii(name))
        self.assertEqual(self.cat.possible_ratings("F-16..."),set().union(*(self.cat.possible_ratings(v["name"]) for v in self.cat.truncated_entries("F-16..."))))
        self.assertFalse(self.cat.possible_ratings("UnmatchedExamplePlayer"))
    def test_confusions(self):
        self.assertEqual(self.cat.possible_ratings("F-IIIA"),self.cat.possible_ratings("F-111A"))
        self.assertEqual(self.cat.possible_ratings("A-IOA"),self.cat.possible_ratings("A-10A"))
    def test_match(self):
        for own,rows,want in [
            ({38},[row(37),row(40)],([(38,40)],"normal")),
            ({38},[row(38),row(40)],([(38,40),(38,41)],"normal")),
            ({38},[row(34),row(40)],([(38,40),(38,41)],"possible_squad")),
            ({38},[row(41)]*5,([(38,41)],"cap_conflict")),
            ({38},[row(43)],([],"high_conflict")),
            ({38},[row(35)],([(38,38)],"normal")),
            ({38},[row(41)],([(38,41)],"normal")),
        ]:self.assertEqual(solve(own,rows),want)
        self.assertEqual(voice_key(0,(0,0)),"down")
        self.assertEqual(voice_key(0,(2,2)),"up07")
        self.assertEqual(voice_key(0,(2,3)),"min07")
        self.assertEqual(constrained_observed_max({38},[row(40),row(38,42)],[(38,40)],"normal"),(40,40))
    def test_consensus_union(self):
        class Small:
            def possible_ratings(self,name):return {"a":{38},"b":{38,39},"c":{40}}[name]
        def obs(n,y=200):
            opts=Small().possible_ratings(n)
            return ("fixed" if len(opts)==1 else "ambiguous",next(iter(opts)) if len(opts)==1 else None,(0,y,18),n)
        e=stable_evidence([[obs("a")],[obs("b")]],Small())
        self.assertEqual(e[0][1],{38,39})
        self.assertFalse(stable_evidence([[obs("a")],[obs("c")]],Small()))
        self.assertEqual(len(stable_evidence([[obs("a",200),obs("a",240)]]*2,Small())),2)
    def test_legal_matchups(self):
        rng=random.Random(9217)
        for i in range(30000):
            top=rng.randint(6,46)
            own=top-rng.randrange(4)
            ev=[]
            for side in (0,1):
                high=rng.randint(0,4)
                ratings=[top]*high+[top-rng.randint(1,3) for _ in range(16-high)]
                rng.shuffle(ratings)
                for actual in ratings:
                    if rng.random()<.2:continue
                    options={actual}
                    if rng.random()<.4:options.add(max(3,min(46,actual+rng.choice([-2,-1,1,2]))))
                    ev.append(row(*options,side=side))
            if not ev:continue
            own_options={own}
            if rng.random()<.25:own_options.add(max(3,min(46,own+rng.choice([-1,1]))))
            pairs,method=solve(own_options,ev)
            self.assertIn((own,top),pairs,(own,top,method))
if __name__=="__main__":unittest.main(verbosity=2)
