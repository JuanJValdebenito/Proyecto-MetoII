#!/usr/bin/env python3
#
# exp-plot.py : figuras y resumen de los experimentos, desde los res-*.txt
#
# Programmer: Maximiliano Correa Valdes
#             Juan Valdebenito Sanhueza
#
# Santiago de Chile, 16/12/2026
#
# Uso: python3 exp-plot.py
#    DATA_DIR     carpeta de los res-*.txt (por defecto .)
#    OUT_DIR      carpeta donde se escriben las figuras (por defecto .)
#    FIG_FORMAT   pdf (por defecto) o png
# Lee los res-*.txt que encuentre (los escriben los exp-*.sh; nunca los
# modifica), dibuja fig-mem (figura 1), fig-step (figura 2) y fig-prune
# (figura 3) e imprime el resumen para el articulo: la tabla 1 (techos de
# memoria, de tiempo y de pila), el costo por nodo con razones de
# aceleracion y pruebas de rangos con signo de Wilcoxon pareadas (exactas,
# con la correccion de Holm), los contadores de hardware, la poda y su
# control negativo. Las corridas que agotan el presupuesto de tiempo son
# datos censurados: una mediana vale mientras menos de la mitad lo agote.
# Requiere matplotlib; la estadistica no usa otras bibliotecas.

import math
import os
import re
import sys

DATA_DIR = os.environ.get("DATA_DIR", ".")
OUT_DIR = os.environ.get("OUT_DIR", ".")
FIG_FORMAT = os.environ.get("FIG_FORMAT", "pdf")
COLS = ("opt variant kind n p seed rep mode rc paths nodes dead_ends pruned "
        "mem_peak minflt cpu_s wall_s rss_kib elapsed_s instr misses").split()
INTS = {"kind", "n", "seed", "rep", "rc", "paths", "nodes", "dead_ends",
        "pruned", "mem_peak", "minflt", "rss_kib", "instr", "misses"}
FLOATS = {"cpu_s", "wall_s", "elapsed_s"}
VARIANTS = ["-R2D", "-R2C", "-R1D", "-ITP", "-ITI", "-PR"]
CHAIN = ["-R2D", "-R2C", "-R1D", "-ITP", "-ITI"]
RECURSIVE = ["-R2D", "-R2C", "-R1D"]
GIB = 2 ** 30
INF = math.inf
P_C = 0.5927   # umbral de percolacion de sitios en la grilla cuadrada
WARNINGS = []

# Colores (categoricos en orden fijo), tintas y grilla de las figuras
SLOT = ["#257de0", "#f47230", "#00b894"]
INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"


def warn(msg):
    WARNINGS.append(msg)
    print("AVISO: " + msg, file=sys.stderr)


def load(name):
    """Corridas de DATA_DIR/<name> (diccionarios) y los parametros
    KEY=VALUE de su encabezado; (None, {}) si el archivo no existe."""
    path = os.path.join(DATA_DIR, name)
    if not os.path.exists(path):
        return None, {}
    rows, params, done = [], {}, False
    with open(path, encoding="utf-8") as f:
        for num, line in enumerate(f, 1):
            if line.startswith("#"):
                if line.startswith("# fin:"):
                    done = True
                for key, val in re.findall(r"\b([A-Z][A-Z0-9_]*)=(\S+)", line):
                    params[key] = val
                continue
            parts = line.split()
            if not parts:
                continue
            if len(parts) != len(COLS):
                warn(f"{name}:{num}: {len(parts)} campos en vez de {len(COLS)}")
                continue
            row = {}
            for key, val in zip(COLS, parts):
                if val == "NA":
                    row[key] = None
                elif key in INTS:
                    row[key] = int(val)
                elif key in FLOATS:
                    row[key] = float(val)
                else:
                    row[key] = val
            rows.append(row)
    if not done:
        warn(f"{name} esta incompleto: falta la linea '# fin'")
    if params.get("QUICK") == "1":
        warn(f"{name} viene de una prueba con QUICK=1: no sirve para el articulo")
    return rows, params


# ---------------------------------------------------------------- estadistica

def quantile(sorted_xs, q):
    """Cuantil q con interpolacion lineal (el de numpy por defecto)."""
    if not sorted_xs:
        return None
    pos = (len(sorted_xs) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(sorted_xs) - 1)
    if pos == lo:
        return sorted_xs[lo]
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (pos - lo)


def quartiles(xs):
    s = sorted(xs)
    return quantile(s, 0.25), quantile(s, 0.5), quantile(s, 0.75)


def censored_median(xs):
    """Mediana con los censurados como INF: None si la mitad o mas lo son."""
    if not xs or 2 * sum(1 for x in xs if x == INF) >= len(xs):
        return None
    return quantile(sorted(xs), 0.5)


def wilcoxon(xs, ys):
    """Prueba de rangos con signo de Wilcoxon, pareada, exacta y bilateral.
    Descarta las diferencias nulas y promedia los rangos empatados."""
    d = [x - y for x, y in zip(xs, ys) if x != y]
    n = len(d)
    if n == 0:
        return 1.0
    order = sorted(range(n), key=lambda i: abs(d[i]))
    rank = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(d[order[j + 1]]) == abs(d[order[i]]):
            j = j + 1
        for k in range(i, j + 1):
            rank[order[k]] = (i + j) / 2 + 1
        i = j + 1
    r2 = [int(round(2 * r)) for r in rank]   # rangos dobles: enteros
    total = sum(r2)
    wplus = sum(r2[i] for i in range(n) if d[i] > 0)
    count = [0] * (total + 1)                # subconjuntos por suma
    count[0] = 1
    for r in r2:
        for s in range(total - r, -1, -1):
            if count[s]:
                count[s + r] = count[s + r] + count[s]
    low = sum(count[:wplus + 1])
    high = sum(count[wplus:])
    return min(1.0, 2 * min(low, high) / 2 ** n)


def holm(pvals):
    """Valores p corregidos por Holm-Bonferroni, en el mismo orden."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (m - k) * pvals[i]))
        adj[i] = run
    return adj


# ------------------------------------------------------------------- formato

def es(x, nd=1):
    """Numero con coma decimal y espacio como separador de miles."""
    if x is None:
        return "NA"
    if x == INF:
        return "inf"
    return f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")


def es_int(n):
    return "NA" if n is None else f"{int(round(n)):,}".replace(",", " ")


def es_sig(x, sig=3):
    """Como es(), con sig cifras significativas y a lo sumo 6 decimales
    (la resolucion de wall_s)."""
    if x is None or x == INF or x == 0:
        return es(x, 0) if x == 0 else es(x)
    nd = sig - 1 - int(math.floor(math.log10(abs(x))))
    return es(x, min(6, max(0, nd)))


def pval(p):
    return "<0,001" if p < 0.001 else es(p, 3)


def section(title):
    print()
    print(title)
    print("-" * len(title))


# ------------------------------------------------------- modelo de memoria

def peak(var, n):
    """Pico contabilizado con -C/-T, en bytes (InitSolveCtx, Linux x86_64)."""
    if var == "-R2D":
        return max(48 + (n + 2) ** 2 + 8 * n + 4 * n * n, 24 + 16 * n + 8 * n * n)
    if var == "-R2C":
        return 24 + (n + 2) ** 2 + 8 * n
    if var == "-ITP":
        return 40 + (n + 2) ** 2 + n * n
    return 24 + (n + 2) ** 2


def ceiling(var, limit):
    """Mayor N impar cuyo pico contabilizado cabe en limit bytes."""
    lo, hi = 1, 65535
    while hi - lo > 2:
        mid = lo + 2 * ((hi - lo) // 4)
        if peak(var, mid) <= limit:
            lo = mid
        else:
            hi = mid
    return lo


# ----------------------------------------------------------------- tabla 1

def nmem_table(rows, params):
    """N_mem medido por (opt, variante): el mayor N probado por debajo de
    toda prueba fallida (cupo en todas sus pruebas), los codigos con que
    fallo el N impar siguiente, si ese N tambien cupo alguna vez (el
    limite varia entre corridas) y si se probo."""
    out = {}
    for opt in ("O2", "O0"):
        for var in VARIANTS:
            runs = [r for r in rows if r["opt"] == opt and r["variant"] == var]
            if not runs:
                continue
            fails = [r["n"] for r in runs if r["rc"] != 0]
            first = min(fails) if fails else INF
            below = [r["n"] for r in runs if r["n"] < first]
            nmem = max(below) if below else None
            nxt = [r["rc"] for r in runs if nmem is not None and r["n"] == nmem + 2]
            codes = sorted({c for c in nxt if c != 0})
            out[(opt, var)] = (nmem, codes, 0 in nxt, bool(codes))
    return out


def stack_table(rows):
    """Por (opt, variante recursiva): el menor N que agota la pila, y si
    todas las repeticiones de ese N y del anterior coinciden. Para las
    iterativas, las corridas en su techo."""
    out, iters = {}, []
    for opt in ("O0", "O2"):
        for var in RECURSIVE:
            runs = [r for r in rows if r["opt"] == opt and r["variant"] == var]
            if not runs:
                continue
            bad = [r["n"] for r in runs if r["rc"] != 0]
            if not bad:
                out[(opt, var)] = (None, False)
                continue
            novf = min(bad)
            at = {r["rc"] for r in runs if r["n"] == novf}
            before = {r["rc"] for r in runs if r["n"] == novf - 4}
            stable = at == {139} and before == {0}
            out[(opt, var)] = (novf, stable)
    for r in rows:
        if r["variant"] not in RECURSIVE:
            iters.append(r)
    return out, iters


def time_table(rows, params):
    """Por variante: N_time y, por N, (corridas, censuradas, mediana)."""
    seeds = int(params.get("TIME_SEEDS", "0"))
    out = {}
    for var in VARIANTS:
        levels = {}
        for r in rows:
            if r["variant"] == var:
                levels.setdefault(r["n"], []).append(r)
        ntime, info = None, {}
        for n in sorted(levels):
            runs = levels[n]
            cens = sum(1 for r in runs if r["rc"] == 124)
            vals = [r["wall_s"] if r["rc"] == 0 else INF for r in runs if r["rc"] in (0, 124)]
            ok = len(vals) == seeds and len(runs) == seeds and 2 * cens < seeds
            info[n] = (len(runs), cens, censored_median(vals) if ok else None)
            if ok and (ntime is None or n == ntime + 1):
                ntime = n
            elif not ok:
                break
        out[var] = (ntime, info)
    return out


def print_table1(nmem, nparams, stack, iters, ntime, tparams):
    section("Tabla 1: techos por variante")
    limit = int(nparams.get("NMEM_KIB", "1048576")) * 1024
    print(f"N_mem: kind 3, ulimit -v {es_int(limit // 1024)} KiB y -MEM 0 (codigo con el N impar siguiente);"
          f" teorico: solo las estructuras, en {es_int(limit)} B")
    if tparams:
        print(f"N_time: kind 1, p = {tparams.get('TIME_P')}, {tparams.get('TIME_SEEDS')} semillas,"
              f" {tparams.get('TIME_B')} s por corrida, -O2")
    print("N_desborde: menor N = 1 (mod 4) de la serpentina que agota la pila (139), -O0 / -O2")
    print(f"{'variante':8} {'teorico':>8} {'N_mem -O2':>14} {'N_mem -O0':>14} {'N_time':>7} {'desborde':>13}")
    for var in VARIANTS:
        cells = []
        for opt in ("O2", "O0"):
            v = nmem.get((opt, var))
            if v is None or v[0] is None:
                cells.append("NA")
            else:
                mark = "*" if v[2] else ""
                cells.append(f"{es_int(v[0])} ({'/'.join(map(str, v[1]))}{mark})" + ("" if v[3] else " !"))
        nt = ntime.get(var, (None, {}))[0] if ntime else None
        ovf = []
        for opt in ("O0", "O2"):
            s = stack.get((opt, var))
            if s is None:
                ovf.append("-")
            else:
                ovf.append((es_int(s[0]) if s[0] else "no") + ("" if s[1] else " !"))
        print(f"{var:8} {es_int(ceiling(var, limit)):>8} {cells[0]:>14} {cells[1]:>14}"
              f" {es_int(nt) if nt else 'NA':>7} {' / '.join(ovf):>13}")
    print("(* = el N siguiente cupo en alguna prueba: el limite varia entre corridas;"
          " ! = falta la prueba del N siguiente o las repeticiones no coinciden: revisar)")
    for r in iters:
        expect = (r["n"] - 1) * (r["n"] + 3) // 2 + 1
        state = "completa" if r["rc"] == 0 and r["nodes"] == expect else f"codigo {r['rc']}"
        print(f"   serpentina {r['opt']} {r['variant']} N = {es_int(r['n'])}: {state}"
              f" ({es_int(r['nodes'])} nodos, {es(r['wall_s'], 2) if r['wall_s'] is not None else 'NA'} s)")


def print_time_levels(ntime, tparams):
    if not ntime:
        return
    section("Techo de tiempo: mediana (s) y corridas censuradas por N, -O2")
    ns = sorted({n for _, info in ntime.values() for n in info})
    print("variante " + " ".join(f"{'N=' + str(n):>16}" for n in ns))
    for var in VARIANTS:
        info = ntime[var][1]
        cells = []
        for n in ns:
            if n not in info:
                cells.append(f"{'':>16}")
                continue
            runs, cens, med = info[n]
            med_s = es_sig(med) if med is not None else "cens."
            cells.append(f"{med_s + ' (' + str(cens) + '/' + str(runs) + ')':>16}")
        print(f"{var:8} " + " ".join(cells))


# -------------------------------------------------------------------- costo

def step_data(rows):
    """Corridas correctas de res-step por (kind, n, opt, variante, modo),
    con las de calentamiento (rep 0) descartadas: {rep: fila}."""
    data = {}
    for r in rows:
        if r["rc"] == 0 and r["rep"] >= 1:
            key = (r["kind"], r["n"], r["opt"], r["variant"], r["mode"])
            data.setdefault(key, {})[r["rep"]] = r
    return data


def ns_per_node(runs):
    return {rep: r["wall_s"] * 1e9 / r["nodes"] for rep, r in runs.items() if r["nodes"]}


def instance_name(kind, n):
    return f"grilla abierta N = {n}" if kind == 0 else f"perfecto N = {es_int(n)}"


def print_step(data):
    insts = sorted({(k[0], k[1]) for k in data}, key=lambda t: (t[0], t[1]))
    if not insts:
        return
    section("Costo por nodo: ns/nodo, mediana [Q1, Q3] (reps)")
    for kind, n in insts:
        print(instance_name(kind, n))
        for var in CHAIN:
            cells = []
            for opt in ("O0", "O2"):
                ns = ns_per_node(data.get((kind, n, opt, var, "full"), {}))
                if ns:
                    q1, md, q3 = quartiles(list(ns.values()))
                    cells.append(f"{opt} {es(md, 2)} [{es(q1, 2)}, {es(q3, 2)}] ({len(ns)})")
                else:
                    cells.append(f"{opt} NA")
            print(f"   {var:5} " + "   ".join(cells))
    section("Razones de aceleracion (mediana de A / mediana de B) y Wilcoxon pareado")
    tests = []
    for kind, n in insts:
        for opt in ("O0", "O2"):
            for a, b in zip(CHAIN, CHAIN[1:]):
                na = ns_per_node(data.get((kind, n, opt, a, "full"), {}))
                nb = ns_per_node(data.get((kind, n, opt, b, "full"), {}))
                reps = sorted(set(na) & set(nb))
                if not reps:
                    continue
                ratio = quartiles(list(na.values()))[1] / quartiles(list(nb.values()))[1]
                p = wilcoxon([na[r] for r in reps], [nb[r] for r in reps]) if len(reps) >= 6 else None
                tests.append([instance_name(kind, n), opt, f"{a} -> {b}", ratio, p, len(reps)])
    adj = holm([t[4] for t in tests if t[4] is not None])
    k = 0
    for t in tests:
        if t[4] is not None:
            t.append(adj[k])
            k = k + 1
        else:
            t.append(None)
    print(f"(Holm sobre {len(adj)} pruebas con 6 o mas repeticiones pareadas)")
    for inst, opt, step, ratio, p, reps, padj in tests:
        ptxt = f"p = {pval(p)}, Holm {pval(padj)}" if p is not None else "sin prueba (pocas repeticiones)"
        print(f"   {inst:24} {opt} {step:15} {es(ratio, 2)}x  {ptxt}  ({reps} pares)")
    section("-O0 / -O2 por variante (razon de medianas de ns/nodo)")
    for kind, n in insts:
        cells = []
        for var in CHAIN:
            a = ns_per_node(data.get((kind, n, "O0", var, "full"), {}))
            b = ns_per_node(data.get((kind, n, "O2", var, "full"), {}))
            if a and b:
                cells.append(f"{var} {es(quartiles(list(a.values()))[1] / quartiles(list(b.values()))[1], 2)}")
        print(f"   {instance_name(kind, n):24} " + "  ".join(cells))
    big = [(kind, n) for kind, n in insts if kind == 0 and n == 7]
    for kind, n in big:
        section("Grilla abierta de N = 7: tiempo de la busqueda (s), mediana")
        for var in CHAIN:
            cells = []
            for opt in ("O0", "O2"):
                runs = data.get((kind, n, opt, var, "full"), {})
                if runs:
                    cells.append(f"{opt} {es(quartiles([r['wall_s'] for r in runs.values()])[1], 1)}")
            print(f"   {var:5} " + "  ".join(cells))
    section("Fallos de pagina menores en la busqueda (minflt), mediana")
    for kind, n in insts:
        cells = []
        for var in CHAIN:
            runs = data.get((kind, n, "O2", var, "full"), {})
            if runs:
                cells.append(f"{var} {es_int(int(quartiles([r['minflt'] for r in runs.values()])[1]))}")
        print(f"   {instance_name(kind, n):24} -O2: " + "  ".join(cells))
    counters = [(k, v) for k, v in data.items() if k[4] == "full" and any(r["instr"] is not None for r in v.values())]
    if not counters:
        print()
        print("(sin contadores de hardware: res-step.txt se midio sin perf)")
        return
    section("Contadores de la busqueda por nodo (corrida completa menos -NOSOLVE), mediana")
    for kind, n in insts:
        print(instance_name(kind, n))
        for var in CHAIN:
            cells = []
            for opt in ("O0", "O2"):
                full = data.get((kind, n, opt, var, "full"), {})
                base = data.get((kind, n, opt, var, "nosolve"), {})
                reps = [r for r in sorted(set(full) & set(base))
                        if full[r]["instr"] is not None and base[r]["instr"] is not None]
                if not reps:
                    cells.append(f"{opt} NA")
                    continue
                ins = [(full[r]["instr"] - base[r]["instr"]) / full[r]["nodes"] for r in reps]
                mis = [(full[r]["misses"] - base[r]["misses"]) / full[r]["nodes"] for r in reps
                       if full[r]["misses"] is not None and base[r]["misses"] is not None]
                cells.append(f"{opt} instr {es(quartiles(ins)[1], 1)}"
                             f" fallos {es(quartiles(mis)[1], 3) if mis else 'NA'}")
            print(f"   {var:5} " + "   ".join(cells))


# --------------------------------------------------------------------- poda

def prune_points(rows):
    """Por (N, p): fraccion con camino, mediana de nodos y de tiempo de cada
    variante (None si esta censurada) y el ahorro por instancia."""
    groups = {}
    for r in rows:
        if r["kind"] == 1:
            groups.setdefault((r["n"], r["p"]), {}).setdefault(r["variant"], {})[r["seed"]] = r
    out = {}
    for (n, p), byvar in sorted(groups.items(), key=lambda t: (t[0][0], float(t[0][1]))):
        pr = byvar.get("-PR", {})
        # -PR agota el tiempo solo si busca: con el inicio aislado del
        # destino, la alcanzabilidad lo vuelve muro y termina sin buscar
        conn = [(r["rc"] == 124) or (r["rc"] == 0 and r["paths"] > 0)
                for r in pr.values() if r["rc"] in (0, 124)]
        point = {"frac": sum(conn) / len(conn) if conn else None, "seeds": len(conn)}
        for var in ("-ITI", "-PR"):
            runs = [r for r in byvar.get(var, {}).values() if r["rc"] in (0, 124)]
            point[var] = {
                "nodes": censored_median([r["nodes"] if r["rc"] == 0 else INF for r in runs]),
                "time": censored_median([r["wall_s"] if r["rc"] == 0 else INF for r in runs]),
                "cens": sum(1 for r in runs if r["rc"] == 124),
                "runs": len(runs),
            }
        saves, wasted = [], []
        iti = byvar.get("-ITI", {})
        for seed, r in pr.items():
            q = iti.get(seed)
            if q is None or r["rc"] != 0 or q["rc"] != 0:
                continue
            if r["paths"] > 0 and q["nodes"]:
                saves.append(1 - r["nodes"] / q["nodes"])
            elif r["paths"] == 0:
                wasted.append(q["nodes"])
        point["saves"] = saves
        point["wasted"] = wasted
        out[(n, p)] = point
    return out


def print_prune(rows, params):
    points = prune_points(rows)
    if points:
        section(f"Poda en percolacion: -PR frente a -ITI ({params.get('PRUNE_B')} s por corrida, -O2)")
        print("N  p     con camino  nodos -ITI      nodos -PR    tiempo -ITI  tiempo -PR"
              "  cens. ITI/PR  ahorro con camino   nodos de -ITI sin camino")
        for (n, p), pt in points.items():
            iti, pr = pt["-ITI"], pt["-PR"]
            sv = pt["saves"]
            svt = f"{es(100 * quartiles(sv)[1], 1)} % (max {es(100 * max(sv), 1)} %)" if sv else "-"
            wt = f"mediana {es_int(int(quartiles(pt['wasted'])[1]))}, max {es_int(max(pt['wasted']))}" if pt["wasted"] else "-"
            frac = es(pt["frac"], 2) if pt["frac"] is not None else "NA"
            print(f"{n:<2} {p:5} {frac:>10}  {es_int(iti['nodes']) if iti['nodes'] is not None else 'cens.':>12}"
                  f"  {es_int(pr['nodes']) if pr['nodes'] is not None else 'cens.':>12}"
                  f"  {es_sig(iti['time']) if iti['time'] is not None else 'cens.':>11}"
                  f"  {es_sig(pr['time']) if pr['time'] is not None else 'cens.':>10}"
                  f"  {iti['cens']:>4}/{pr['cens']:<4}  {svt:>18}   {wt}")
    perf_rows = [r for r in rows if r["kind"] == 3 and r["rc"] == 0 and r["rep"] >= 1]
    if perf_rows:
        n = perf_rows[0]["n"]
        t = {v: {r["rep"]: r["wall_s"] for r in perf_rows if r["variant"] == v} for v in ("-ITI", "-PR")}
        reps = sorted(set(t["-ITI"]) & set(t["-PR"]))
        if reps:
            mi = quartiles(list(t["-ITI"].values()))[1]
            mp = quartiles(list(t["-PR"].values()))[1]
            p = wilcoxon([t["-PR"][r] for r in reps], [t["-ITI"][r] for r in reps])
            section(f"Control negativo: perfecto N = {es_int(n)}, -O2")
            print(f"   -ITI {es(mi, 3)} s, -PR {es(mp, 3)} s (poda incluida): -PR / -ITI = {es(mp / mi, 2)},"
                  f" Wilcoxon p = {pval(p)} ({len(reps)} pares)")


# ------------------------------------------------------------------ figuras

def setup(plt):
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.size": 7,
        "axes.titlesize": 7,
        "axes.labelsize": 7,
        "xtick.labelsize": 6.5,
        "ytick.labelsize": 6.5,
        "legend.fontsize": 6.5,
        "text.color": INK,
        "axes.labelcolor": INK2,
        "axes.edgecolor": AXIS,
        "axes.linewidth": 0.6,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.minor.width": 0.4,
        "ytick.minor.width": 0.4,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.5,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "lines.linewidth": 1.2,
        "legend.frameon": False,
        "pdf.fonttype": 42,
        "savefig.dpi": 300,
    })


def save(plt, fig, name):
    path = os.path.join(OUT_DIR, f"{name}.{FIG_FORMAT}")
    fig.savefig(path, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print(f"escrita {path}")


def tick_es(x, _pos=None):
    """Etiqueta de eje: entero con espacio de miles o decimal con coma."""
    if x == 0:
        return "0"
    if abs(x - round(x)) < 1e-9:
        return es_int(int(round(x)))
    return es(x, 2).rstrip("0").rstrip(",")


def fig_mem(plt, rows):
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
    pts = {}
    for r in rows:
        if r["rc"] == 0 and r["opt"] == "O2" and r["kind"] == 3 and r["mode"] == "full":
            pts.setdefault(r["variant"], []).append(
                (r["n"], r["mem_peak"] / 2 ** 20, r["rss_kib"] / 1024 if r["rss_kib"] else None))
    if not pts:
        return
    series = [("-R2D", "-R2D", "o", "-"), ("-ITP", "-ITP", "s", "--"),
              ("-ITI", "-R2C, -R1D, -ITI, -PR", "^", "-.")]
    fig, ax = plt.subplots(figsize=(3.5, 2.45))
    handles = []
    for k, (var, label, marker, ls) in enumerate(series):
        p = sorted(pts.get(var, []))
        if not p:
            continue
        ns = [t[0] for t in p]
        ax.plot(ns, [t[1] for t in p], color=SLOT[k], ls=ls, marker=marker, ms=3.2)
        rss = [(t[0], t[2]) for t in p if t[2] is not None]
        ax.plot([t[0] for t in rss], [t[1] for t in rss], ls="none", marker=marker, ms=5.5,
                mfc="none", mec=SLOT[k], mew=0.8)
        handles.append(Line2D([], [], color=SLOT[k], ls=ls, marker=marker, ms=3.2, label=label))
    allp = [t for v in pts.values() for t in v]
    nmin = min(t[0] for t in allp)
    nmax = max(t[0] for t in allp)
    ymin = min(min(t[1] for t in allp), min(t[2] for t in allp if t[2] is not None))
    ax.axhline(1024, color=INK2, lw=0.7, zorder=1)
    ax.text(nmin / 1.1, 1024 * 1.12, "1 GiB", color=INK2, fontsize=6.5, va="bottom")
    handles.append(Line2D([], [], color=INK2, lw=1.0, label="contabilizada (mem_peak)"))
    handles.append(Line2D([], [], color=INK2, ls="none", marker="o", ms=5.5, mfc="none", mew=0.8,
                          label="RSS máximo"))
    ax.set_xscale("log")
    ax.set_yscale("log", base=2)
    xt = [1000 * 2 ** k for k in range(-6, 7) if nmin / 1.2 <= 1000 * 2 ** k <= nmax * 1.2]
    yt = [4 ** k for k in range(-5, 6) if ymin / 2 <= 4 ** k <= 2048]
    ax.xaxis.set_major_locator(FixedLocator(xt))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(FuncFormatter(tick_es))
    ax.yaxis.set_major_locator(FixedLocator(yt))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_formatter(FuncFormatter(tick_es))
    ax.set_xlim(nmin / 1.2, nmax * 1.3)
    ax.set_ylim(ymin / 1.6, 3000)
    ax.set_xlabel("N (laberinto perfecto)")
    ax.set_ylabel("Memoria pico (MiB)")
    ax.legend(handles=handles, loc="lower right", handlelength=2.6)
    save(plt, fig, "fig-mem")


def fig_step(plt, data):
    from matplotlib.lines import Line2D
    insts = sorted({(k[0], k[1]) for k in data})
    open_ns = [n for kind, n in insts if kind == 0]
    perfect = [n for kind, n in insts if kind == 3]
    panels = []
    if open_ns:
        panels.append((0, open_ns, f"(a) Grilla abierta, N = {' y '.join(str(n) for n in open_ns)}"))
    if perfect:
        panels.append((3, perfect[-1:], f"({'b' if open_ns else 'a'}) Laberinto perfecto, N = {es_int(perfect[-1])}"))
    if not panels:
        return
    fig, axes = plt.subplots(len(panels), 1, figsize=(3.5, 1.85 * len(panels)), squeeze=False)
    markers = ["o", "s", "D"]
    for ax, (kind, ns, title) in zip(axes[:, 0], panels):
        handles = []
        for j, opt in enumerate(("O0", "O2")):
            for m, n in enumerate(ns):
                xs, md, lo, hi = [], [], [], []
                for i, var in enumerate(CHAIN):
                    v = ns_per_node(data.get((kind, n, opt, var, "full"), {}))
                    if not v:
                        continue
                    q1, q2, q3 = quartiles(list(v.values()))
                    off = (-0.17 if opt == "O0" else 0.17) + (m - (len(ns) - 1) / 2) * 0.12
                    xs.append(i + off)
                    md.append(q2)
                    lo.append(q2 - q1)
                    hi.append(q3 - q2)
                if xs:
                    ax.errorbar(xs, md, yerr=[lo, hi], fmt=markers[m], color=SLOT[j], ms=3.6,
                                mfc=SLOT[j] if m == 0 else "white", mec=SLOT[j], mew=0.8,
                                elinewidth=0.9, capsize=0, ls="none")
            handles.append(Line2D([], [], color=SLOT[j], marker="o", ls="none", ms=3.6, label=f"-{opt}"))
        if len(ns) > 1:
            for m, n in enumerate(ns):
                handles.append(Line2D([], [], color=INK2, marker=markers[m], ls="none", ms=3.6,
                                      mfc=INK2 if m == 0 else "white", mew=0.8, label=f"N = {n}"))
        ax.set_xticks(range(len(CHAIN)))
        ax.set_xticklabels(CHAIN)
        ax.set_xlim(-0.6, len(CHAIN) - 0.4)
        ax.set_ylim(bottom=0)
        ax.grid(axis="x", visible=False)
        ax.set_ylabel("ns por nodo")
        ax.set_title(title, loc="left", color=INK)
        ax.legend(handles=handles, loc="upper right", ncol=2 if len(handles) > 2 else len(handles),
                  handletextpad=0.2, columnspacing=0.9)
        ax.set_ylim(top=ax.get_ylim()[1] * 1.22)
    fig.tight_layout(h_pad=0.8)
    save(plt, fig, "fig-step")


def fig_prune(plt, rows, params):
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FixedLocator, FuncFormatter, MultipleLocator, NullLocator
    points = prune_points(rows)
    if not points:
        return
    budget = float(params.get("PRUNE_B", "nan"))
    ns = sorted({n for n, _ in points})
    styles = ["-", "--", ":", "-."]
    fig, axes = plt.subplots(3, 1, figsize=(3.5, 4.5), sharex=True)
    handles = []
    top = 1
    for k, n in enumerate(ns):
        ls = styles[k % len(styles)]
        pts = [(float(p), pt) for (m, p), pt in points.items() if m == n]
        pts.sort(key=lambda t: t[0])
        axes[0].plot([t[0] for t in pts if t[1]["frac"] is not None],
                     [t[1]["frac"] for t in pts if t[1]["frac"] is not None],
                     color=INK2, ls=ls, marker="o", ms=3, label=f"N = {n}")
        for j, var in enumerate(("-ITI", "-PR")):
            marker = "o" if var == "-ITI" else "^"
            node_pts = [(p, pt[var]["nodes"]) for p, pt in pts if pt[var]["nodes"] is not None]
            time_pts = [(p, max(pt[var]["time"], 1e-6)) for p, pt in pts if pt[var]["time"] is not None]
            top = max([top] + [t[1] for t in node_pts])
            axes[1].plot([t[0] for t in node_pts], [t[1] for t in node_pts], color=SLOT[j], ls=ls,
                         marker=marker, ms=3.4)
            axes[2].plot([t[0] for t in time_pts], [t[1] for t in time_pts], color=SLOT[j], ls=ls,
                         marker=marker, ms=3.4)
            handles.append(Line2D([], [], color=SLOT[j], ls=ls, marker=marker, ms=3.4, label=f"{var}, N = {n}"))
    for ax in axes:
        ax.axvline(P_C, color=AXIS, lw=0.7, zorder=1)
    axes[0].text(P_C, 1.02, " $p_c$", color=INK2, fontsize=6.5, va="bottom", ha="left")
    axes[0].set_ylim(-0.03, 1.12)
    axes[0].set_ylabel("Fracción con camino")
    axes[0].legend(loc="upper left")
    axes[1].set_yscale("symlog", linthresh=1)
    # casi un orden de magnitud sobre el mayor punto, para no cortarlo
    axes[1].set_ylim(0, top * 8)
    axes[1].yaxis.set_major_locator(FixedLocator([0] + [10 ** k for k in range(0, 13, 2)]))
    axes[1].yaxis.set_minor_locator(NullLocator())
    axes[1].set_ylabel("Nodos (mediana)")
    axes[1].legend(handles=handles, loc="upper left", ncol=2, columnspacing=0.9)
    axes[2].set_yscale("log")
    if budget == budget:
        axes[2].axhline(budget, color=INK2, lw=0.7)
        axes[2].text(axes[2].get_xlim()[0], budget * 1.6, f"  presupuesto ({es_int(int(budget))} s)",
                     color=INK2, fontsize=6, va="bottom")
    axes[2].set_ylabel("Tiempo (s, mediana)")
    axes[2].set_xlabel("p (probabilidad de celda libre)")
    axes[2].xaxis.set_major_locator(MultipleLocator(0.05))
    axes[2].xaxis.set_major_formatter(FuncFormatter(tick_es))
    for ax in axes:
        ax.grid(axis="x", visible=False)
    fig.tight_layout(h_pad=0.6)
    save(plt, fig, "fig-prune")


# --------------------------------------------------------------------- main

def main():
    env = os.path.join(DATA_DIR, "res-env.txt")
    section("Equipo (res-env.txt)")
    if os.path.exists(env):
        with open(env, encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#"):
                    print("   " + line.rstrip())
                    if line.startswith("aviso:"):
                        WARNINGS.append(line.strip())
    else:
        warn("no esta res-env.txt (bash exp-env.sh)")
    mem, _ = load("res-mem.txt")
    nmem, nparams = load("res-nmem.txt")
    stack, _ = load("res-stack.txt")
    step, _ = load("res-step.txt")
    tim, tparams = load("res-time.txt")
    prune, pparams = load("res-prune.txt")
    stack_t, iters = stack_table(stack) if stack else ({}, [])
    ntime = time_table(tim, tparams) if tim else {}
    print_table1(nmem_table(nmem, nparams) if nmem else {}, nparams, stack_t, iters, ntime, tparams)
    print_time_levels(ntime, tparams)
    if mem:
        section("Memoria (res-mem.txt, -O2): RSS maximo / pico contabilizado, en el mayor N")
        for var in VARIANTS:
            pts = sorted((r["n"], r) for r in mem if r["variant"] == var and r["rc"] == 0)
            if pts:
                n, r = pts[-1]
                print(f"   {var:5} N = {es_int(n):>7}: pico {es(r['mem_peak'] / 2 ** 20, 1)} MiB,"
                      f" RSS {es(r['rss_kib'] / 1024, 1)} MiB, razon {es(r['rss_kib'] * 1024 / r['mem_peak'], 3)}")
        failed = [r for r in mem if r["rc"] != 0]
        for r in failed:
            warn(f"res-mem.txt: {r['variant']} N = {r['n']} termino con codigo {r['rc']}")
    data = step_data(step) if step else {}
    print_step(data)
    if prune:
        print_prune(prune, pparams)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        warn("falta matplotlib (python3-matplotlib): no se dibujan las figuras")
        return 1
    setup(plt)
    section("Figuras")
    os.makedirs(OUT_DIR, exist_ok=True)
    if mem:
        fig_mem(plt, mem)
    if data:
        fig_step(plt, data)
    if prune:
        fig_prune(plt, prune, pparams)
    if WARNINGS:
        print()
        print(f"{len(WARNINGS)} avisos: revisar antes de usar estos resultados en el articulo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
