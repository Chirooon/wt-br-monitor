"""Public aircraft BR lookup. No game memory or hidden data."""
from pathlib import Path
import json,re,unicodedata
from runtime_paths import ROOT
def norm(name):
    name=unicodedata.normalize("NFKC",name).casefold()
    return "".join(c for c in name if c.isalnum())
def ocr_fold(key):
    return key.translate(str.maketrans({"i":"1","l":"1","o":"0"}))

TRUNCATION=re.compile(r"\.\s*\.\s*\.|"+chr(8230)+r"|(?:[.\u201e\u2022]\s*){2,}[-–]?\s*$")
def is_truncated(name):
    return bool(TRUNCATION.search(name))
class Catalog:
    def __init__(self):
        raw=json.loads((ROOT/"air_rb_catalog.json").read_text(encoding="utf-8"))
        self.index={};self.full_index={};self.marked=set();self.glyph_index={};self.by_id={v["id"]:v for v in raw["vehicles"]}
        for v in raw["vehicles"]:
            key=norm(v["name"])
            if key:
                self.index.setdefault(key,[]).append(v);self.full_index.setdefault(key,[]).append(v)
            glyph=v["name"][0] if not v["name"][0].isalnum() else None
            if glyph:
                self.marked.add(key);self.glyph_index.setdefault((glyph,key),[]).append(v)
            # Gaijin's scoreboard often omits the marketing name after the
            # model designator. Index the designator as an alias, but include
            # *every* variant sharing that alias. Ambiguous values stay unknown.
            token=v["name"].split()[0]
            alias=norm(token)
            if alias!=key and len(alias)>=3 and any(c.isdigit() for c in alias):
                self.index.setdefault(alias,[]).append(v)
                if glyph:
                    self.marked.add(alias);self.glyph_index.setdefault((glyph,alias),[]).append(v)
        self.fold_index={}
        for key,entries in self.index.items():
            if any(c.isdigit() for c in key):
                self.fold_index.setdefault(ocr_fold(key),[]).extend(entries)
    @staticmethod
    def unique(entries):
        return list({v["id"]:v for v in entries}.values())
    def truncated_entries(self,name):
        prefix=TRUNCATION.split(name,maxsplit=1)[0].strip()
        key=norm(prefix)
        if len(key)<3 or not any(c.isalpha() for c in key):return []
        if len(key)<5 and not (any(c.isdigit() for c in key) and re.search(r"[-_]",prefix)):return []
        matches=[v for k,entries in self.full_index.items() if k.startswith(key) for v in entries]
        # An OCR-read flag prefix may disappear or turn into a character.
        if len(key)>4 and key[0] in "o0cdqil1b8sh5":
            matches.extend(v for k,entries in self.full_index.items() if k in self.marked and k.startswith(key[1:]) for v in entries)
        # Preserve *every* possible completion of the visible prefix.
        return self.unique(matches)
    def entries(self,name):
        if is_truncated(name):return self.truncated_entries(name)
        key=norm(name)
        if len(key)<3:return []
        entries=self.index.get(key,[])
        # Exact visible national symbol can narrow the variant, but only
        # where the official catalog's glyph is actually present.
        stripped=name.strip()
        if stripped and not stripped[0].isalnum():
            exact_glyph=self.glyph_index.get((stripped[0],key))
            if exact_glyph:entries=exact_glyph
        if not entries:
            # WinRT OCR can turn the flag/circle/diamond prefix of WT's
            # custom font into a stray character. Recover only if the
            # remainder is a known nationally marked aircraft name.
            # Do not strip arbitrary characters from valid model names.
            if len(key)>3 and key[0] in "o0cdqil1b8sh5":
                tail=key[1:]
                if tail in self.marked:entries=self.index.get(tail,[])
                elif not entries:
                    # Repeated 1 digits can be read as uppercase I (F-111C).
                    fixed=re.sub(r"[il]{2,3}(?=[a-z]?$)",lambda m:"1"*len(m[0]),tail)
                    if fixed!=tail and fixed in self.marked:entries=self.index.get(fixed,[])
            if not entries and len(key)>=4 and (re.search(r"[-_]",name) or any(c.isdigit() for c in key)):
                # Conservative, explicit I/l/1 and O/0 equivalence only;
                # no fuzzy nearest-string guess or invented aircraft.
                entries=self.fold_index.get(ocr_fold(key),[])
                if len(key)>4 and key[0] in "o0cdqil1b8sh5":
                    entries=list(entries)+[v for v in self.fold_index.get(ocr_fold(key[1:]),[]) if not v["name"][0].isalnum()]
            if not entries:return []
        return self.unique(entries)
    def possible_ratings(self,name):
        entries=self.entries(name)
        if not entries:return set()
        ratings=set()
        for v in entries:
            if v.get("variable") and "max_tick" not in v:return set()
            # Inclusive superset of published BR range; never claim an
            # intermediate loadout exists or infer a specific loadout.
            lo=v["tick"];hi=v.get("max_tick",lo)
            ratings.update(range(lo,hi+1))
        return ratings
    def possible_fixed(self,name):
        entries=self.entries(name)
        if not entries or any(v["variable"] for v in entries):return set()
        return {v["tick"] for v in entries}
    def lookup(self,name):
        entries=self.entries(name)
        if not entries:return "unknown",None
        if any(v["variable"] for v in entries):return "custom",None
        ticks={v["tick"] for v in entries}
        if len(ticks)>1:return "ambiguous",None
        return "fixed",next(iter(ticks))
    def extract(self,boxes,w,h,top,original_h,side):
        # One entry per screen row, not per unique aircraft type. The crop
        # contains the vehicle-name column, not the player-name column.
        groups=[]
        for box in sorted(boxes,key=lambda a:a["y"]+a["h"]/2):
            cy=box["y"]+box["h"]/2
            if groups and abs(groups[-1][0]-cy)<=max(5,box["h"]*.6):groups[-1][1].append(box)
            else:groups.append([cy,[box]])
        out=[]
        for cy,words in groups:
            words.sort(key=lambda a:a["x"])
            # OCR can put a score or decorative icon in a separate word.
            # Ignore standalone numeric scores, not digits inside names.
            # Preserve the complete candidate and reject truncated aircraft.
            text=" ".join(x["text"] for x in words)
            if is_truncated(text):
                out.append(("unknown",None,(side,(top+cy/h*original_h)*1440,18),text));continue
            candidates=[text]
            clean=[x["text"] for x in words]
            while clean and re.fullmatch(r"[0-9.,]+",clean[0]):clean=clean[1:]
            candidates.append(" ".join(clean))
            # Remove separated non-name icon OCR (single symbol) only.
            candidates.append(" ".join(x for x in clean if any(c.isalnum() for c in x)))
            matches=[(self.lookup(t),t) for t in candidates]
            valid=[(r,t) for r,t in matches if r[0]!="unknown"]
            if not valid:
                if not (any(c.isalpha() for c in text) and any(c.isdigit() for c in text)):continue
                kind,tick,name="unknown",None,text
            else:(kind,tick),name=max(valid,key=lambda q:len(norm(q[1])))
            y=(top+cy/h*original_h)*1440
            rh=max(x["h"] for x in words)/h*original_h*1440
            out.append((kind,tick,(side,y,rh),name))
        return out


    def extract_wide(self,boxes,w,h,top,original_h,side,left,width):
        self.last_extract_stats={"ocr_row_groups":0,"catalog_rows":0,"column_rejected":0,"truncated_rows":0,"unreadable_rows":0}
        # Search the actual team half for a repeated, vertically aligned
        # aircraft column. Only complete catalog matches become candidates.
        groups=[]
        for box in sorted(boxes,key=lambda a:a["y"]+a["h"]/2):
            cy=box["y"]+box["h"]/2
            if groups and abs(groups[-1][0]-cy)<=max(4,box["h"]*.55):groups[-1][1].append(box)
            else:groups.append([cy,[box]])
        self.last_extract_stats["ocr_row_groups"]=len(groups)
        candidates=[];unmatched=[]
        for cy,words in groups:
            words.sort(key=lambda a:a["x"])
            segments=[]
            for word in words:
                if segments:
                    prev=segments[-1][-1]
                    gap=word["x"]-prev["x"]-prev["w"]
                    if gap<=max(8,min(word["h"],prev["h"])*.9):
                        segments[-1].append(word);continue
                segments.append([word])
            for seq in segments:
                text=" ".join(x["text"] for x in seq)
                options=[(text,seq)]
                # UI icons sometimes look like a lone symbol or numeric score.
                clean=list(seq)
                while clean and (not any(c.isalnum() for c in clean[0]["text"]) or re.fullmatch(r"[0-9.,]+",clean[0]["text"])):clean=clean[1:]
                while clean and not any(c.isalnum() for c in clean[-1]["text"]):clean=clean[:-1]
                if clean:options.append((" ".join(x["text"] for x in clean),clean))
                matched=False
                for name,part in options:
                    kind,tick=self.lookup(name)
                    if kind=="unknown":continue
                    x1=min(v["x"] for v in part);x2=max(v["x"]+v["w"] for v in part)
                    edge=(x2 if side==0 else x1)/w*width+left
                    center=(x1+x2)/2/w*width+left
                    yy=(top+cy/h*original_h)*1440
                    rh=max(v["h"] for v in part)/h*original_h*1440
                    start=x1/w*width+left
                    end=x2/w*width+left
                    candidates.append((kind,tick,(side,yy,rh),name,edge,center,start,end))
                    matched=True
                    break
                if not matched and any(c.isalpha() for c in text) and (any(c.isdigit() for c in text) or is_truncated(text) or "-" in text):
                    x1=min(v["x"] for v in seq);x2=max(v["x"]+v["w"] for v in seq)
                    start=x1/w*width+left;end=x2/w*width+left
                    yy=(top+cy/h*original_h)*1440;rh=max(v["h"] for v in seq)/h*original_h*1440
                    unmatched.append(("unknown",None,(side,yy,rh),"",end if side==0 else start,(start+end)/2,start,end))
        self.last_extract_stats["catalog_rows"]=len({round(v[2][1]/8) for v in candidates})
        if not candidates:return []
        # Aircraft names are often right-aligned (left team), left-aligned
        # (right team), or centered, depending on UI version and aspect ratio.
        clusters=[]
        for axis in (4,5,6,7):
            for seed in candidates:
                group=[v for v in candidates if abs(v[axis]-seed[axis])<.035]
                rows={}
                for v in group:
                    key=round(v[2][1]/8)
                    if key not in rows or len(norm(v[3]))>len(norm(rows[key][3])):rows[key]=v
                clusters.append((axis,seed[axis],list(rows.values())))
        axis,anchor,best=max(clusters,key=lambda g:(len(g[2]),sum(v[0]=="fixed" for v in g[2])))
        # Require a genuine column; one accidental nickname match is not a
        # scoreboard. A single exact match in the standard vehicle region is
        # allowed only if its source is otherwise unambiguous.
        if len(best)<2:
            v=best[0]
            standard=(.14<=v[5]<=.32) if side==0 else (.68<=v[5]<=.86)
            if not standard:return []
        self.last_extract_stats["column_rejected"]=max(0,self.last_extract_stats["catalog_rows"]-len(best))
        self.last_extract_stats["truncated_rows"]=sum(is_truncated(v[3]) for v in best)
        # Count apparent unreadable vehicle-like rows in the established
        # column, but never turn their unrecognized OCR text into BR evidence.
        if len(best)>=4:
            known_y=[v[2][1] for v in best]
            for v in unmatched:
                if abs(v[axis]-anchor)>.018 or any(abs(v[2][1]-y)<12 for y in known_y):continue
                if not min(known_y)-40<=v[2][1]<=max(known_y)+40:continue
                best.append(v);known_y.append(v[2][1])
                self.last_extract_stats["unreadable_rows"]+=1
        return [v[:4] for v in sorted(best,key=lambda q:q[2][1])]
