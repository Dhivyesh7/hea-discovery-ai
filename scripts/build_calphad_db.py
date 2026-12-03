"""Build data/calphad/hea_core.tdb from the open SGTE binary collection (Hallstedt, Calphad 89 (2025) 102833).

    pip install -r requirements-calphad.txt
    python scripts/build_calphad_db.py            # downloads the supplementary files (~8 MB) on first run

Steps (docs/CALPHAD.md explains why):
 1. parse every binary dataset for the 105 pairs of the 15 core elements;
 2. keep datasets that load in pycalphad, use a single-species liquid, are not 3rd-generation and are not marked
    'incomplete' / 'old'; per pair prefer the canonical sigma (10:4:16), Laves (2:1) and mu (1:4:2:6) models, then the
    most recent assessment, then the Landolt-Boernstein (LB) selection;
 3. merge with the SGTE unary 5.0 data: pure-element terms of LIQUID/FCC/BCC/HCP/A12/A13 come from the unary file,
    interaction terms from the binaries; each file's private functions are renamed to avoid clashes;
 4. one value per parameter (pure-element terms of shared sigma/Laves/mu phases differ between files: the most common
    value is kept, ties by the most recent file) and no vacancies on substitutional sublattices of shared phases;
 5. ordered phases are dropped except B2, which is rebuilt as one shared B2_BCC phase (0.5:0.5:3, disordered part
    BCC_A2) from the 18 datasets that model it that way.
"""
from __future__ import annotations

import collections
import glob
import itertools
import os
import re
import sys
import urllib.request
import warnings
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hea.calphad import CORE_ELEMENTS  # noqa: E402

warnings.filterwarnings("ignore")
RAW = ROOT / "data" / "raw" / "sgte_binary_2025"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "calphad"   # optional output folder
URL = "https://ars.els-cdn.com/content/image/1-s2.0-S0364591625000367-{}"
FILES = ["mmc3.zip", "mmc4.zip"]          # mmc3: binary datasets, mmc4: SGTE unary 5.0
STDP = {"LIQUID", "FCC_A1", "BCC_A2", "HCP_A3", "CBCC_A12", "CUB_A13"}
CANON = {"SIGMA": (10.0, 4.0, 16.0), "LAVES": (2.0, 1.0), "MU": (1.0, 4.0, 2.0, 6.0)}


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        p = RAW / f
        if not p.exists():
            print("downloading", f)
            req = urllib.request.Request(URL.format(f), headers={"User-Agent": "Mozilla/5.0 (HEA Discovery AI build script)"})
            p.write_bytes(urllib.request.urlopen(req, timeout=120).read())
        with zipfile.ZipFile(p) as z:
            z.extractall(RAW / f[:-4])


def main():
    import symengine as se
    from pycalphad import Database
    from tinydb import where

    fetch()
    core = list(CORE_ELEMENTS)
    CU = {x.upper() for x in core} | {"VA"}
    D = RAW / "mmc3" / "datasets" / "datasets"
    pair_of = lambda fn: tuple(re.findall(r"[A-Z][a-z]?", os.path.basename(fn).split("-")[0]))
    cand = [f for f in sorted(glob.glob(str(D / "*.tdb"))) if len(pair_of(f)) == 2 and set(pair_of(f)) <= set(core)]
    dbs, rows = {}, []
    for f in cand:
        fn = os.path.basename(f)
        a, b = pair_of(f)
        txt = open(f, encoding="latin-1").read()
        yy = re.search(r"-(\d{2})", fn)
        year = None if not yy else (2000 + int(yy.group(1)) if int(yy.group(1)) < 40 else 1900 + int(yy.group(1)))
        r = dict(file=fn, pair="-".join(sorted((a, b), key=core.index)), year=year, LB=fn.endswith("-LB.tdb"),
                 gen3=bool(re.search(r"THETA|LNTHETA", txt)) or "-3g" in fn, ok=False)
        try:
            db = Database.from_string(txt, fmt="tdb")
            liq = db.phases.get("LIQUID")
            r["ok"] = liq is not None and len(liq.sublattices) == 1 and all(len(s.constituents) == 1 for s in liq.constituents[0])
            r["tcp_canon"] = all(tuple(p.sublattices) == CANON[k] for n, p in db.phases.items()
                                 for k in [("SIGMA" if n.startswith("SIGMA") else "LAVES" if "LAVES" in n else "MU" if n.startswith("MU") else None)] if k)
            dbs[fn] = db
        except Exception as ex:
            r["error"] = str(ex)[:120]
        rows.append(r)
    inv = pd.DataFrame(rows)
    good = inv[inv.ok & ~inv.gen3 & ~inv.file.str.contains(r"incomplete|-old", case=False)]
    sel = pd.DataFrame([dict(pair=p, chosen=g.sort_values(["tcp_canon", "year", "LB"], ascending=False).iloc[0].file,
                             year=g.sort_values(["tcp_canon", "year", "LB"], ascending=False).iloc[0].year, n_candidates=len(g))
                        for p, g in good.groupby("pair")])
    print("pairs:", len(sel), "of", len(list(itertools.combinations(core, 2))))
    year_of = dict(zip(sel.chosen, sel.year))

    ut = open(RAW / "mmc4" / "unary50_bengt.tdb", encoding="latin-1").read().replace("ORTHORHOMBIC_?", "ORTHORHOMBIC_X")
    U = Database.from_string(ut, fmt="tdb")
    names = lambda cons: [sorted(s.name for s in sub) for sub in cons]
    els_of = lambda ca: {s.name for sub in ca for s in sub}

    def subs(e, ren):
        try:
            return e.subs(ren) if ren else e
        except AttributeError:
            return e

    M = Database()
    M.elements = {e for e in U.elements if e in CU | {"/-"}}
    M.species = {s for s in U.species if s.name in CU}
    M.refstates = {k: v for k, v in U.refstates.items() if k in M.elements}
    M.symbols.update(U.symbols)
    for n in STDP:
        if n in U.phases:
            p = U.phases[n]
            cons = tuple(frozenset(s for s in sub if s.name in CU) for sub in p.constituents)
            if all(cons):
                M.add_phase(n, {k: v for k, v in p.model_hints.items() if k not in ("ordered_phase", "disordered_phase")}, p.sublattices)
                M.add_phase_constituents(n, names(cons))
    for q in U._parameters.all():
        if q["phase_name"] in M.phases and els_of(q["constituent_array"]) <= CU:
            M._parameters.insert(dict(q) | {"reference": "unary"})
    renamed, users = [], collections.Counter()
    for k, r in enumerate(sel.itertuples()):
        B = dbs[r.chosen]
        ren = {se.Symbol(s): se.Symbol(f"{s}_{k}") for s in B.symbols if s not in U.symbols}
        for s, e in B.symbols.items():
            if s not in U.symbols:
                M.symbols[f"{s}_{k}"] = subs(e, ren)
        pmap = {}
        for n, p in B.phases.items():
            users[n] += 1
            if "disordered_phase" in p.model_hints or n in ("A2_BCC", "A1_FCC", "FCC_4SL"):
                continue
            hints = {kk: v for kk, v in p.model_hints.items() if kk not in ("ordered_phase", "disordered_phase")}
            name = n
            if n in M.phases:
                P = M.phases[n]
                if tuple(P.sublattices) != tuple(p.sublattices) or len(P.constituents) != len(p.constituents):
                    name = f"{n}_{r.pair.replace('-', '')}".upper()
                    renamed.append((r.chosen, n, name))
                elif hints and not P.model_hints:
                    P.model_hints.update(hints)
            if name in M.phases:
                P = M.phases[name]
                M.add_phase_constituents(name, names(tuple(a | b for a, b in zip(P.constituents, p.constituents))))
            else:
                M.add_phase(name, hints, p.sublattices)
                M.add_phase_constituents(name, names(p.constituents))
            pmap[n] = name
        for q in B._parameters.all():
            n = q["phase_name"]
            if n not in pmap or (pmap[n] in STDP and len(els_of(q["constituent_array"]) - {"VA"}) < 2):
                continue
            M._parameters.insert(dict(q) | {"phase_name": pmap[n], "parameter": subs(q["parameter"], ren), "reference": r.chosen})

    def dedupe():
        key = lambda q: (q["phase_name"], tuple(tuple(sorted(s.name for s in sub)) for sub in q["constituent_array"]),
                         q["parameter_type"], q["parameter_order"], str(q.get("diffusing_species")))
        groups = collections.defaultdict(list)
        for d in M._parameters.all():
            groups[key(d)].append((d.doc_id, d["reference"], str(d["parameter"])))
        remove, conflicts = [], []
        for k_, L in groups.items():
            if len(L) > 1:
                cnt = collections.Counter(x[2] for x in L)
                top = max(cnt.values())
                keep = max([x for x in L if cnt[x[2]] == top], key=lambda x: (x[1] == "unary", year_of.get(x[1], 0)))
                if len(cnt) > 1:
                    conflicts.append((k_[0], "/".join(":".join(s) for s in k_[1]), k_[2], len(L), len(cnt), keep[1]))
                remove += [x[0] for x in L if x[0] != keep[0]]
        M._parameters.remove(doc_ids=remove)
        return conflicts

    conflicts = dedupe()
    for n, P in list(M.phases.items()):          # no substitutional vacancies in shared phases
        if not (n in STDP or users[n] >= 2):
            continue
        bad = [i for i, sub in enumerate(P.constituents) if len(sub) > 1 and any(s.name == "VA" for s in sub)]
        if bad:
            P.constituents = tuple(frozenset(s for s in sub if s.name != "VA") if i in bad else sub for i, sub in enumerate(P.constituents))
            M._parameters.remove(doc_ids=[d.doc_id for d in M._parameters.search(where("phase_name") == n)
                                          if any(any(s.name == "VA" for s in d["constituent_array"][i]) for i in bad)])
    metals = sorted(x.upper() for x in core)          # shared B2 ordering on top of BCC_A2
    hints = {"ihj_magnetic_afm_factor": -1.0, "ihj_magnetic_structure_factor": 0.4, "ordered_phase": "B2_BCC", "disordered_phase": "BCC_A2"}
    M.add_phase("B2_BCC", dict(hints), (0.5, 0.5, 3.0))
    M.add_phase_constituents("B2_BCC", [metals, metals, ["VA"]])
    M.phases["BCC_A2"].model_hints.update({"ordered_phase": "B2_BCC", "disordered_phase": "BCC_A2"})
    for k, r in enumerate(sel.itertuples()):
        B = dbs[r.chosen]
        if "B2_BCC" in B.phases and tuple(B.phases["B2_BCC"].sublattices) == (0.5, 0.5, 3.0):
            ren = {se.Symbol(s): se.Symbol(f"{s}_{k}") for s in B.symbols if s not in U.symbols}
            for q in B._parameters.search(where("phase_name") == "B2_BCC"):
                M._parameters.insert(dict(q) | {"parameter": subs(q["parameter"], ren), "reference": r.chosen})
    conflicts += dedupe()

    OUT.mkdir(parents=True, exist_ok=True)
    allc = inv.groupby("pair").file.apply(";".join).rename("all_candidates")
    sel.merge(allc, left_on="pair", right_index=True).to_csv(OUT / "dataset_selection.csv", index=False)
    pd.DataFrame(conflicts, columns=["phase", "constituents", "type", "n_files", "n_distinct_values", "kept_from"]).to_csv(OUT / "merge_conflicts.csv", index=False)
    tdb = OUT / "hea_core.tdb"
    M.to_file(str(tdb), if_exists="overwrite", if_incompatible="fix")
    hdr = ("$ hea_core.tdb - merged CALPHAD database for HEA Discovery AI (15 elements: " + " ".join(CORE_ELEMENTS) + ")\n"
           "$ Built from the SGTE collection of binary datasets, B. Hallstedt, Calphad 89 (2025) 102833, doi:10.1016/j.calphad.2025.102833\n"
           "$ (CC BY 4.0) and the SGTE unary 5.0 element data supplied with it. One binary dataset per pair (dataset_selection.csv).\n"
           "$ Binary extrapolation only: no ternary parameters. Built by scripts/build_calphad_db.py. Not an assessed multicomponent database.\n$\n")
    tdb.write_text(hdr + tdb.read_text())
    print(f"wrote {tdb}: {len(M.phases)} phases, {len(M._parameters)} parameters; renamed phases: {renamed}")


if __name__ == "__main__":
    main()
