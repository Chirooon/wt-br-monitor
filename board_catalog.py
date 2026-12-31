"""Public aircraft BR lookup. No game memory or hidden data."""
from pathlib import Path
import json,re,unicodedata
from runtime_paths import ROOT
def norm(name):
    name=unicodedata.normalize("NFKC",name).casefold()
    return "".join(c for c in name if c.isalnum())
class Catalog:
    def __init__(self):
        raw=json.loads((ROOT/"air_rb_catalog.json").read_text(encoding="utf-8"))
        self.index={};self.marked=set();self.glyph_index={};self.by_id={v["id"]:v for v in raw["vehicles"]}
        for v in raw["vehicles"]:
            key=norm(v["name"])
            if key:self.index.setdefault(key,[]).append(v)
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
    def entries(self,name):
        if "..." in name or "…" in name:return []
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
            if not entries:return []
        return entries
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
            if "..." in text or "…" in text:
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
        # Search the actual team half for a repeated, vertically aligned
        # aircraft column. Only complete catalog matches become candidates.
        groups=[]
        for box in sorted(boxes,key=lambda a:a["y"]+a["h"]/2):
            cy=box["y"]+box["h"]/2
            if groups and abs(groups[-1][0]-cy)<=max(4,box["h"]*.55):groups[-1][1].append(box)
            else:groups.append([cy,[box]])
        candidates=[]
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
                if "..." in text or "…" in text:continue
                options=[(text,seq)]
                # UI icons sometimes look like a lone symbol or numeric score.
                clean=list(seq)
                while clean and (not any(c.isalnum() for c in clean[0]["text"]) or re.fullmatch(r"[0-9.,]+",clean[0]["text"])):clean=clean[1:]
                while clean and not any(c.isalnum() for c in clean[-1]["text"]):clean=clean[:-1]
                if clean:options.append((" ".join(x["text"] for x in clean),clean))
                for name,part in options:
                    kind,tick=self.lookup(name)
                    if kind=="unknown":continue
                    x1=min(v["x"] for v in part);x2=max(v["x"]+v["w"] for v in part)
                    edge=(x2 if side==0 else x1)/w*width+left
                    center=(x1+x2)/2/w*width+left
                    yy=(top+cy/h*original_h)*1440
                    rh=max(v["h"] for v in part)/h*original_h*1440
                    candidates.append((kind,tick,(side,yy,rh),name,edge,center))
                    break
        if not candidates:return []
        # Aircraft names are often right-aligned (left team), left-aligned
        # (right team), or centered, depending on UI version and aspect ratio.
        clusters=[]
        for axis in (4,5):
            for seed in candidates:
                group=[v for v in candidates if abs(v[axis]-seed[axis])<.035]
                rows={}
                for v in group:
                    key=round(v[2][1]/8)
                    if key not in rows or len(norm(v[3]))>len(norm(rows[key][3])):rows[key]=v
                clusters.append(list(rows.values()))
        best=max(clusters,key=lambda g:(len(g),sum(v[0]=="fixed" for v in g)))
        # Require a genuine column; one accidental nickname match is not a
        # scoreboard. A single exact match in the standard vehicle region is
        # allowed only if its source is otherwise unambiguous.
        if len(best)<2:
            v=best[0]
            standard=(.14<=v[5]<=.32) if side==0 else (.68<=v[5]<=.86)
            if not standard:return []
        return [v[:4] for v in sorted(best,key=lambda q:q[2][1])]
