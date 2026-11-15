"""Generates the theine wiki figures as standalone SVGs (white card background,
so they read in GitHub's light and dark themes)."""
import pathlib, sys
OUT = pathlib.Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

INK, MUTED, LINE, PANEL = "#1f2328", "#59636e", "#d0d7de", "#f6f8fa"
TEAL, TEAL_L, TEAL_XL = "#0b7285", "#66b8c4", "#e3f4f6"
AMBER, RUST, GRAY, RED = "#c9932a", "#c65a3a", "#8c959f", "#cf222e"
BROWN = "#7a5230"
FONT = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

def svg(w, h, body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">
<defs>
  <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker>
  <marker id="aht" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{TEAL}"/></marker>
  <marker id="ahr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{RUST}"/></marker>
  <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#fde7e2"/><line x1="0" y1="0" x2="0" y2="6" stroke="{RUST}" stroke-width="2"/></pattern>
</defs>
<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="12" fill="#ffffff" stroke="{LINE}"/>
{body}
</svg>
'''

def text(x, y, s, size=14, fill=INK, weight="normal", anchor="start", family=None, style=""):
    fam = f' font-family="{family}"' if family else ""
    st = f' font-style="{style}"' if style else ""
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}"{fam}{st}>{s}</text>'

def box(x, y, w, h, fill=PANEL, stroke=LINE, rx=10, sw=1.2, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'

def arrow(d, color=MUTED, marker="ah", sw=1.8, dash=None):
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" marker-end="url(#{marker})"{ds}/>'

def pill(x, y, s, fill=TEAL, color="#ffffff", size=12):
    w = 7.2 * len(s) + 16
    return box(x, y - 14, w, 20, fill=fill, stroke=fill, rx=10) + text(x + w / 2, y, s, size, color, "600", "middle")

def write(name, content):
    (OUT / name).write_text(content)

# ---------------------------------------------------------------- architecture
def architecture():
    b = []
    # callers
    b.append(box(30, 190, 200, 190, fill="#ffffff", stroke=INK, sw=1.5))
    b.append(text(130, 218, "Caller processes", 16, weight="700", anchor="middle"))
    for i, s in enumerate(["get/2", "put/4 · delete/2", "fetch/3 (loader)"]):
        b.append(text(130, 252 + 26 * i, s, 13, MUTED, anchor="middle", family=MONO))
    b.append(text(130, 350, "any number, on", 12, MUTED, anchor="middle"))
    b.append(text(130, 366, "any scheduler", 12, MUTED, anchor="middle"))
    # persistent_term
    b.append(box(30, 430, 200, 72, fill="#ffffff", stroke=LINE))
    b.append(text(130, 456, "persistent_term", 14, weight="600", anchor="middle", family=MONO))
    b.append(text(130, 478, "%Config{}, written once", 12, MUTED, anchor="middle"))
    b.append(text(130, 494, "read on every call", 12, MUTED, anchor="middle"))
    b.append(arrow("M130,382 L130,426", MUTED))
    # entries table
    b.append(box(330, 36, 350, 118, fill=TEAL_XL, stroke=TEAL, sw=1.5))
    b.append(text(505, 64, "Entries table", 16, weight="700", anchor="middle"))
    b.append(text(505, 86, "public ETS :set · read_concurrency", 12, MUTED, anchor="middle"))
    b.append(text(505, 116, "{key, value, id, weight,", 12.5, INK, anchor="middle", family=MONO))
    b.append(text(505, 134, " written_at, expires_at}", 12.5, INK, anchor="middle", family=MONO))
    # read buffer
    b.append(box(330, 214, 350, 132, fill="#ffffff", stroke=TEAL, sw=1.5))
    b.append(text(505, 240, "Read buffer", 16, weight="700", anchor="middle"))
    b.append(text(505, 260, "lossy · rings per scheduler and partition · :atomics", 12, MUTED, anchor="middle"))
    for r in range(3):
        y = 276 + r * 20
        b.append(text(350, y + 12, f"s{r+1}", 11, MUTED, family=MONO))
        for c in range(14):
            filled = c < [9, 5, 12][r]
            b.append(box(372 + c * 21, y, 18, 14, fill=TEAL_L if filled else PANEL, stroke=LINE, rx=2, sw=0.8))
    # write events
    b.append(box(330, 404, 350, 98, fill="#ffffff", stroke=AMBER, sw=1.5))
    b.append(text(505, 432, "Write events", 16, weight="700", anchor="middle"))
    b.append(text(505, 452, "lossless · Erlang messages", 12, MUTED, anchor="middle"))
    b.append(text(505, 470, "{:put, key, id, …}  {:removed, key, id}", 12, INK, anchor="middle", family=MONO))
    b.append(text(505, 490, "callers block above write_hwm (1024)", 12, MUTED, anchor="middle"))
    # maintenance
    b.append(box(772, 132, 220, 382, fill=PANEL, stroke=LINE, sw=1.2))
    b.append(box(766, 126, 220, 382, fill=PANEL, stroke=LINE, sw=1.2))
    b.append(box(760, 120, 220, 382, fill=PANEL, stroke=INK, sw=1.5))
    b.append(text(870, 148, "Maintenance process", 16, weight="700", anchor="middle"))
    b.append(text(870, 167, "one per partition (default 1)", 12, MUTED, anchor="middle"))
    inner = [("Policy · W-TinyLFU", ["window · probation ·", "protected (private ETS)"]),
             ("Frequency sketch", ["4-bit count-min", "in :atomics"]),
             ("Expiry index", ["ordered_set of", "{expires_at, key}"])]
    for i, (h, lines) in enumerate(inner):
        y = 186 + i * 102
        b.append(box(776, y, 188, 88, fill="#ffffff", stroke=LINE))
        b.append(text(870, y + 26, h, 14, weight="600", anchor="middle"))
        for j, l in enumerate(lines):
            b.append(text(870, y + 50 + 18 * j, l, 12, MUTED, anchor="middle"))
    # arrows: hot path (teal)
    b.append(arrow("M232,226 C280,226 280,100 326,100", TEAL, "aht", 2.4))
    b.append(text(236, 118, "lookup /", 12, TEAL, "600"))
    b.append(text(236, 133, "insert", 12, TEAL, "600"))
    b.append(arrow("M232,280 L326,280", TEAL, "aht", 2.4))
    b.append(text(240, 271, "record id", 12, TEAL, "600"))
    b.append(arrow("M232,340 C280,340 280,452 326,452", AMBER, "ah", 2.0))
    b.append(text(240, 478, "write:", 12, "#9a6b12", "600"))
    b.append(text(240, 493, "send event", 12, "#9a6b12", "600"))
    # arrows: amortized (gray)
    b.append(arrow("M682,280 L756,280", MUTED))
    b.append(text(719, 270, "drain", 12, MUTED, anchor="middle"))
    b.append(arrow("M682,452 L756,452", MUTED))
    b.append(text(719, 442, "apply", 12, MUTED, anchor="middle"))
    b.append(arrow("M820,118 C820,70 740,70 684,80", MUTED, dash="5 4"))
    b.append(text(760, 52, "evict / expire", 12, MUTED, anchor="middle"))
    b.append(text(760, 67, "(delete exact version)", 11, MUTED, anchor="middle"))
    # legend
    b.append(f'<line x1="330" y1="534" x2="362" y2="534" stroke="{TEAL}" stroke-width="2.4"/>')
    b.append(text(370, 538, "caller's hot path (a hit never writes to ETS)", 12, MUTED))
    b.append(f'<line x1="690" y1="534" x2="722" y2="534" stroke="{MUTED}" stroke-width="1.8"/>')
    b.append(text(730, 538, "amortized, off the hot path", 12, MUTED))
    b.append(text(30, 538, "Owner process holds every table", 12, MUTED))
    b.append(text(30, 554, "and atomics array: a maintenance", 12, MUTED))
    b.append(text(30, 570, "crash loses no data.", 12, MUTED))
    write("architecture.svg", svg(1010, 590, "\n".join(b)))

# ---------------------------------------------------------------- read buffer
def read_buffer():
    b = []
    slots = 16
    x0, cw = 250, 34
    rows = [("scheduler 1", 3, 11, False), ("scheduler 2", 6, 9, False),
            ("scheduler 3", 2, 2 + slots + 3, True), ("scheduler 4", 0, 0, False)]
    b.append(text(30, 40, "One ring per scheduler (default 64 slots; 16 drawn). A hit writes the entry's integer id;", 14, MUTED))
    b.append(text(30, 60, "the maintenance process later reads every slot between head and tail.", 14, MUTED))
    for r, (label, head, tail, over) in enumerate(rows):
        y = 100 + r * 70
        b.append(text(36, y + 22, f"process on {label}", 13, INK))
        b.append(text(36, y + 40, "→ stripe " + str(r + 1), 12, MUTED, family=MONO))
        for c in range(slots):
            seq_live = [s for s in range(head, tail) if s % slots == c]
            fill = PANEL
            if seq_live:
                fill = TEAL_L
            if over and c in [(head + k) % slots for k in range(tail - head - slots)]:
                fill = "url(#hatch)"
            b.append(box(x0 + c * cw, y + 8, cw - 4, 30, fill=fill, stroke=LINE, rx=3, sw=1))
        if tail > head:
            hc = (max(head, tail - slots)) % slots
            tc = tail % slots
            b.append(text(x0 + hc * cw + 15, y + 58, "head", 11, MUTED, anchor="middle", family=MONO))
            b.append(text(x0 + tc * cw + 15, y + 4, "tail", 11, TEAL, "600", anchor="middle", family=MONO))
        else:
            b.append(text(x0 + 15, y + 58, "head = tail (empty)", 11, MUTED, family=MONO))
    # overflow note
    b.append(box(812, 252, 16, 16, fill="url(#hatch)", stroke=LINE, rx=2))
    b.append(text(834, 265, "ring full: newer reads", 12, RUST, "600"))
    b.append(text(812, 283, "overwrote undrained ones", 12, RUST))
    b.append(text(812, 299, "(dropped samples, by design)", 12, RUST))
    # steps
    y = 412
    b.append(box(30, y, 950, 128, fill=PANEL, stroke=LINE))
    b.append(text(50, y + 28, "What a hit does (at most three atomics ops, never blocks, never loops)", 14, INK, "700"))
    steps = [("1", "s = scheduler_id − 1 (mod stripes)", "picks the stripe; no thread-local hash needed"),
             ("2", "t = :atomics.add_get(tail) − 1", "claims a sequence number; the tails double as the hit counter"),
             ("3", ":atomics.put(slot t mod 64, id)", "records the access; ids are integers, so :atomics can hold them"),
             ("4", "every 32nd t: CAS drain flag, send :drain", "at most one drain message is ever in flight")]
    for i, (n, code, why) in enumerate(steps):
        yy = y + 54 + i * 19
        b.append(text(54, yy, n, 12.5, TEAL, "700"))
        b.append(text(72, yy, code, 12.5, INK, family=MONO))
        b.append(text(440, yy, why, 12.5, MUTED))
    write("read-buffer.svg", svg(1010, 560, "\n".join(b)))

# ---------------------------------------------------------------- W-TinyLFU
def wtinylfu():
    b = []
    # new entry
    b.append(text(40, 128, "new entry", 13, MUTED, anchor="start"))
    b.append(arrow("M60,138 L60,168 L96,168", MUTED))
    # window
    b.append(box(100, 120, 190, 96, fill=TEAL_XL, stroke=TEAL, sw=1.5))
    b.append(text(195, 148, "Window", 16, weight="700", anchor="middle"))
    b.append(text(195, 168, "LRU · starts at 1%", 12, MUTED, anchor="middle"))
    b.append(text(195, 186, "absorbs bursts of", 12, MUTED, anchor="middle"))
    b.append(text(195, 202, "brand-new keys", 12, MUTED, anchor="middle"))
    # admission
    b.append(f'<circle cx="420" cy="168" r="62" fill="#ffffff" stroke="{INK}" stroke-width="1.5"/>')
    b.append(text(420, 152, "TinyLFU", 15, weight="700", anchor="middle"))
    b.append(text(420, 172, "freq(candidate)", 11.5, INK, anchor="middle", family=MONO))
    b.append(text(420, 188, "> freq(victim) ?", 11.5, INK, anchor="middle", family=MONO))
    b.append(arrow("M292,168 L354,168", MUTED))
    b.append(text(323, 158, "overflow", 11, MUTED, anchor="middle"))
    # main region
    b.append(box(540, 60, 430, 220, fill=PANEL, stroke=INK, sw=1.4))
    b.append(text(755, 84, "Main region · segmented LRU (≈99%)", 15, weight="700", anchor="middle"))
    b.append(box(560, 100, 170, 160, fill="#ffffff", stroke=LINE))
    b.append(text(645, 128, "Probation", 15, weight="700", anchor="middle"))
    b.append(text(645, 148, "≈20% of main", 12, MUTED, anchor="middle"))
    b.append(text(645, 176, "LRU end =", 12, MUTED, anchor="middle"))
    b.append(text(645, 192, "the victim", 12, MUTED, anchor="middle"))
    b.append(box(780, 100, 170, 160, fill="#ffffff", stroke=LINE))
    b.append(text(865, 128, "Protected", 15, weight="700", anchor="middle"))
    b.append(text(865, 148, "≈80% of main", 12, MUTED, anchor="middle"))
    b.append(text(865, 176, "entries read again", 12, MUTED, anchor="middle"))
    b.append(text(865, 192, "while on probation", 12, MUTED, anchor="middle"))
    b.append(arrow("M732,150 L776,150", TEAL, "aht", 2))
    b.append(text(754, 141, "hit", 11, TEAL, "600", anchor="middle"))
    b.append(arrow("M776,226 L732,226", MUTED))
    b.append(text(754, 246, "demote", 11, MUTED, anchor="middle"))
    b.append(arrow("M482,168 L556,168", TEAL, "aht", 2))
    b.append(text(518, 158, "admit", 11, TEAL, "600", anchor="middle"))
    # loser
    b.append(arrow("M420,232 L420,300", RUST, "ahr", 1.8))
    b.append(text(420, 320, "the loser is evicted", 13, RUST, "600", anchor="middle"))
    b.append(text(420, 337, "(candidate if rejected, victim if admitted)", 12, MUTED, anchor="middle"))
    # sketch
    b.append(box(60, 300, 230, 72, fill="#ffffff", stroke=LINE))
    b.append(text(175, 326, "Frequency sketch", 14, weight="600", anchor="middle"))
    b.append(text(175, 346, "4 × 4-bit counters per key,", 12, MUTED, anchor="middle"))
    b.append(text(175, 362, "halved every 10 × max_size", 12, MUTED, anchor="middle"))
    b.append(arrow("M292,320 L362,212", MUTED, dash="4 3"))
    # climber
    b.append(f'<path d="M195,116 C230,60 600,50 640,58" fill="none" stroke="{BROWN}" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#ah)" marker-start="url(#ah)"/>')
    b.append(text(420, 38, "hill climber moves the window / protected boundary to maximise hit rate", 12.5, BROWN, "600", anchor="middle"))
    b.append(text(560, 392, "1 in 128 rejected candidates with frequency ≥ 6 is admitted anyway (Caffeine's hash-flooding guard)", 12, MUTED, anchor="middle"))
    write("wtinylfu.svg", svg(1010, 410, "\n".join(b)))

# ---------------------------------------------------------------- charts
def hbar_chart(name, title, groups, xmax, ticks, fmt, ref_lines=(), w=1010, label_w=190, note=None):
    rows = sum(len(g[1]) for g in groups) + len(groups)
    rh = 26
    top = 70
    h = top + rows * rh + 70 + (20 if note else 0)
    x0, x1 = 30 + label_w, w - 90
    sc = lambda v: x0 + (x1 - x0) * v / xmax
    b = [text(30, 36, title, 16, weight="700")]
    y = top
    for gname, items in groups:
        b.append(text(30, y + 16, gname, 13, MUTED, "700"))
        y += rh
        for lab, val, color, ann in items:
            b.append(text(x0 - 10, y + 15, lab, 13, INK, anchor="end", family=MONO))
            b.append(f'<rect x="{x0}" y="{y+3}" width="{max(1,sc(val)-x0):.1f}" height="17" rx="3" fill="{color}"/>')
            b.append(text(sc(val) + 6, y + 16, ann or fmt(val), 12, INK, "600"))
            y += rh
    bottom = y + 6
    for t in ticks:
        X = sc(t)
        b.append(f'<line x1="{X:.1f}" y1="{top}" x2="{X:.1f}" y2="{bottom}" stroke="{LINE}" stroke-width="1"/>')
        b.append(text(X, bottom + 18, fmt(t), 11.5, MUTED, anchor="middle"))
    for v, lab, color in ref_lines:
        X = sc(v)
        b.append(f'<line x1="{X:.1f}" y1="{top-8}" x2="{X:.1f}" y2="{bottom}" stroke="{color}" stroke-width="1.6" stroke-dasharray="5 4"/>')
        b.append(text(X + 4, top - 12, lab, 11.5, color, "600"))
    if note:
        b.append(text(30, bottom + 44, note, 12, MUTED))
    write(name, svg(w, h + (10 if note else 0), "\n".join(b)))

def read_throughput():
    C = {"ets": GRAY, "theine_unbounded": TEAL_L, "theine": TEAL, "cachex": AMBER, "nebulex": RUST}
    data = {"n = 1,000 keys": [("ets", 1.00), ("theine_unbounded", 0.70), ("theine", 0.62), ("cachex", 0.30), ("nebulex", 0.09)],
            "n = 1,000,000 keys": [("ets", 1.00), ("theine_unbounded", 0.75), ("theine", 0.64), ("cachex", 0.34), ("nebulex", 0.11)]}
    groups = [(g, [(s, v, C[s], f"{v:.2f}×") for s, v in items]) for g, items in data.items()]
    hbar_chart("read-throughput.svg", "Read throughput relative to raw :ets.lookup/2 (4 readers, Zipf keys, 3-tuple values)",
               groups, 1.1, [0, 0.25, 0.5, 0.75, 1.0], lambda v: f"{v:g}×",
               ref_lines=[(0.65, "A2 target 0.65×", BROWN)],
               note="Development laptop (i5-5257U, 2 cores × 2 threads, OTP 28), final gate 2026-11-13. Higher is better.")

def write_throughput():
    data = {"overwrites of existing keys": [("1 partition", 193.87, GRAY), ("2 partitions", 332.30, TEAL_L), ("4 partitions", 435.1, TEAL)],
            "new keys, each evicting one": [("1 partition", 102.8, GRAY), ("2 partitions", 154.49, TEAL_L), ("4 partitions", 217.47, TEAL)]}
    base = {g: items[0][1] for g, items in data.items()}
    groups = [(g, [(s, v, c, f"{v:.0f}k/s  ({v/base[g]:.2f}×)") for s, v, c in items]) for g, items in data.items()]
    hbar_chart("write-throughput.svg", "Sustained writes by partitions (4 writers, max_size 100,000, thousands of puts/s)",
               groups, 500, [0, 100, 200, 300, 400, 500], lambda v: f"{v:g}k",
               note="Development laptop (2 cores × 2 threads): writers and maintenance processes share two cores. Mean of 3 runs.")

def hit_cost():
    # approximate per-hit costs measured in isolation (specs/00, 01, 09 decisions)
    segs = {"ets": [("ETS lookup", 205, GRAY)],
            "unbounded": [("ETS lookup", 205, GRAY), ("config", 16, AMBER), ("hit counter", 24, RUST), ("call + match", 19, "#d8dee4")],
            "bounded": [("ETS lookup", 205, GRAY), ("config", 16, AMBER), ("scheduler id", 7, BROWN), ("claim tail", 25, TEAL), ("write slot", 23, TEAL_L), ("call + match", 13, "#d8dee4")]}
    labels = {"ets": ":ets.lookup/2", "unbounded": "theine, unbounded", "bounded": "theine, bounded"}
    w, x0, x1 = 1010, 230, 900
    xmax = 320
    sc = lambda v: x0 + (x1 - x0) * v / xmax
    b = [text(30, 36, "Where a cache hit's time goes (one reader, ns, approximate)", 16, weight="700")]
    y = 70
    for k in ["ets", "unbounded", "bounded"]:
        b.append(text(x0 - 12, y + 24, labels[k], 13.5, INK, anchor="end", family=MONO))
        x = 0
        for lab, v, col in segs[k]:
            b.append(f'<rect x="{sc(x):.1f}" y="{y+6}" width="{sc(x+v)-sc(x):.1f}" height="28" fill="{col}" stroke="#ffffff" stroke-width="1"/>')
            if v >= 40:
                b.append(text((sc(x) + sc(x + v)) / 2, y + 25, lab, 12, "#ffffff" if col in (GRAY, TEAL) else INK, "600", anchor="middle"))
            x += v
        b.append(text(sc(x) + 8, y + 25, f"≈{x} ns  ({x/205:.2f}×)", 12.5, INK, "600"))
        y += 52
    # legend
    lx, ly = 230, y + 14
    for lab, col in [("config (persistent_term)", AMBER), ("hit counter (:counters)", RUST), ("scheduler id", BROWN),
                     ("claim tail (atomics add_get)", TEAL), ("write slot (atomics put)", TEAL_L), ("call + match", "#d8dee4")]:
        b.append(f'<rect x="{lx}" y="{ly-11}" width="14" height="14" rx="2" fill="{col}"/>')
        b.append(text(lx + 20, ly + 1, lab, 12, MUTED))
        lx += 20 + 7.0 * len(lab) + 26
        if lx > 860:
            lx, ly = 230, ly + 22
    b.append(text(30, ly + 34, "Measured one operation at a time on the development laptop; Benchee runs put the bounded hit at 1.4–1.6× ETS at p50.", 12, MUTED))
    b.append(text(30, ly + 52, "A bounded hit counts itself through the read buffer's tail, so it skips the :counters op an unbounded hit pays.", 12, MUTED))
    write("hit-cost.svg", svg(w, ly + 72, "\n".join(b)))

def write_cost():
    rows = [(":ets.insert/2", 1.0, 1.0, GRAY, "1×"),
            ("insert + id + send (bare)", 2.8, 4.2, AMBER, "2.8–4.2×"),
            ("put/4, bursts of 1,000", 5.8, 8.0, TEAL, "5.8–8.0×"),
            ("put/4, sustained", 16.8, 21.1, RUST, "16.8–21.1×")]
    w, x0, x1 = 1010, 300, 900
    xmax = 22
    sc = lambda v: x0 + (x1 - x0) * v / xmax
    b = [text(30, 36, "Cost of one write, relative to one :ets.insert/2 (one writer, bounded cache)", 16, weight="700")]
    y, top = 66, 66
    for lab, lo, hi, col, ann in rows:
        b.append(text(x0 - 12, y + 20, lab, 13, INK, anchor="end", family=MONO))
        b.append(f'<rect x="{x0}" y="{y+6}" width="{sc(lo)-x0:.1f}" height="20" rx="3" fill="{col}"/>')
        if hi > lo:
            b.append(f'<rect x="{sc(lo):.1f}" y="{y+6}" width="{sc(hi)-sc(lo):.1f}" height="20" rx="3" fill="{col}" opacity="0.4"/>')
        b.append(text(sc(hi) + 8, y + 21, ann, 12.5, INK, "600"))
        y += 40
    bottom = y
    for t in [0, 5, 10, 15, 20]:
        X = sc(t)
        b.append(f'<line x1="{X:.1f}" y1="{top}" x2="{X:.1f}" y2="{bottom}" stroke="{LINE}"/>')
        b.append(text(X, bottom + 18, f"{t}×", 11.5, MUTED, anchor="middle"))
    X = sc(10)
    b.append(f'<line x1="{X:.1f}" y1="{top-6}" x2="{X:.1f}" y2="{bottom}" stroke="{BROWN}" stroke-width="1.6" stroke-dasharray="5 4"/>')
    b.append(text(X + 4, top - 10, "burst gate ≤ 10×", 11.5, BROWN, "600"))
    b.append(text(30, bottom + 48, "One message send (290–330 ns) costs more than the insert itself (145–214 ns). A sustained writer outruns the one", 12, MUTED))
    b.append(text(30, bottom + 66, "maintenance process and is paced by it: that is the backpressure that keeps the table bounded. Faded = range across shapes.", 12, MUTED))
    write("write-cost.svg", svg(w, bottom + 86, "\n".join(b)))

HIT = [("OLTP", "1,000", 32.83, 39.77, 35.50), ("OLTP", "2,000", 42.47, 45.44, 41.89), ("OLTP", "5,000", 53.65, 55.16, 52.40),
       ("DS1", "1M", 3.09, 14.14, 14.59), ("DS1", "4M", 20.24, 45.88, 45.91), ("DS1", "8M", 43.03, 70.45, 70.45),
       ("S3", "100k", 2.33, 11.73, 11.99), ("S3", "400k", 12.04, 42.60, 42.32), ("P3", "50k", 6.86, 25.73, 26.44),
       ("loop", "1,000", 0.00, 58.67, 59.29), ("zipf", "10k", 56.61, 64.03, 64.46), ("zipf", "100k", 76.41, 79.71, 79.74)]

def hitrate():
    w, x0, x1 = 1010, 210, 880
    sc = lambda v: x0 + (x1 - x0) * v / 100
    top = 96
    rh = 30
    b = [text(30, 36, "Hit rate: LRU vs theine (W-TinyLFU, adaptive window)", 16, weight="700")]
    # legend
    lx = 30
    for lab, kind in [("LRU", "lru"), ("theine (default, adaptive)", "theine"), ("theine_static (fixed 1% window)", "static")]:
        if kind == "lru":
            b.append(f'<circle cx="{lx+7}" cy="62" r="6" fill="{GRAY}"/>')
        elif kind == "theine":
            b.append(f'<circle cx="{lx+7}" cy="62" r="7" fill="{TEAL}"/>')
        else:
            b.append(f'<circle cx="{lx+7}" cy="62" r="7" fill="none" stroke="{BROWN}" stroke-width="2"/>')
        b.append(text(lx + 20, 66, lab, 12.5, MUTED))
        lx += 20 + 7.3 * len(lab) + 30
    y = top
    prev = None
    for trace, size, lru, th, st in HIT:
        if trace != prev and prev is not None:
            b.append(f'<line x1="30" y1="{y-4}" x2="{w-30}" y2="{y-4}" stroke="{LINE}"/>')
        b.append(text(30, y + 15, trace if trace != prev else "", 13, INK, "700"))
        b.append(text(x0 - 14, y + 15, size, 12.5, MUTED, anchor="end", family=MONO))
        b.append(f'<line x1="{sc(lru):.1f}" y1="{y+10}" x2="{sc(th):.1f}" y2="{y+10}" stroke="{TEAL_L}" stroke-width="4"/>')
        b.append(f'<circle cx="{sc(lru):.1f}" cy="{y+10}" r="6" fill="{GRAY}"/>')
        b.append(f'<circle cx="{sc(st):.1f}" cy="{y+10}" r="7" fill="none" stroke="{BROWN}" stroke-width="2"/>')
        b.append(f'<circle cx="{sc(th):.1f}" cy="{y+10}" r="6" fill="{TEAL}"/>')
        b.append(text(sc(max(th, st)) + 14, y + 15, f"+{th-lru:.1f} pts", 12, TEAL, "700"))
        prev = trace
        y += rh
    bottom = y
    for t in range(0, 101, 20):
        X = sc(t)
        b.append(f'<line x1="{X:.1f}" y1="{top-6}" x2="{X:.1f}" y2="{bottom}" stroke="{LINE}" stroke-dasharray="2 3"/>')
        b.append(text(X, bottom + 18, f"{t}%", 11.5, MUTED, anchor="middle"))
    b.append(text(30, bottom + 46, "Trace replays with maintenance driven synchronously, so every row is deterministic. Points = gain of theine over LRU.", 12, MUTED))
    write("hitrate.svg", svg(w, bottom + 64, "\n".join(b)))

def oltp():
    sizes = ["1,000", "2,000", "5,000"]
    series = [("LRU", [32.83, 42.47, 53.65], GRAY),
              ("theine_static (1% window)", [35.50, 41.89, 52.40], "#a9c9cf"),
              ("theine (adaptive)", [39.77, 45.44, 55.16], TEAL),
              ("ARC (published, Megiddo & Modha)", [38.93, 46.08, 55.25], AMBER)]
    w, h = 1010, 420
    x0, y0, y1 = 90, 330, 80
    ymin, ymax = 25, 60
    sy = lambda v: y0 - (y0 - y1) * (v - ymin) / (ymax - ymin)
    b = [text(30, 36, "OLTP, a recency-heavy database trace: where the adaptive window earns its keep", 16, weight="700")]
    for t in range(25, 61, 5):
        Y = sy(t)
        b.append(f'<line x1="{x0}" y1="{Y:.1f}" x2="{w-40}" y2="{Y:.1f}" stroke="{LINE}" stroke-dasharray="2 3"/>')
        b.append(text(x0 - 10, Y + 4, f"{t}%", 11.5, MUTED, anchor="end"))
    gw = (w - 40 - x0) / 3
    bw = 46
    for i, s in enumerate(sizes):
        gx = x0 + i * gw + (gw - 4 * bw - 3 * 10) / 2
        for j, (lab, vals, col) in enumerate(series):
            v = vals[i]
            X = gx + j * (bw + 10)
            b.append(f'<rect x="{X:.1f}" y="{sy(v):.1f}" width="{bw}" height="{y0-sy(v):.1f}" rx="3" fill="{col}"/>')
            b.append(text(X + bw / 2, sy(v) - 6, f"{v:.1f}", 11.5, INK, "600", anchor="middle"))
        b.append(text(x0 + i * gw + gw / 2, y0 + 22, f"max_size {s}", 13, INK, anchor="middle", family=MONO))
    lx = x0
    for lab, _, col in series:
        b.append(f'<rect x="{lx}" y="{h-48}" width="14" height="14" rx="2" fill="{col}"/>')
        b.append(text(lx + 20, h - 36, lab, 12.5, MUTED))
        lx += 20 + 7.0 * len(lab) + 28
    b.append(text(x0, h - 14, "The axis starts at 25%. ARC figures are from the ARC paper; ARC also keeps ghost entries for evicted keys, theine does not.", 12, MUTED))
    write("oltp.svg", svg(w, h, "\n".join(b)))

architecture(); read_buffer(); wtinylfu(); read_throughput(); write_throughput(); hit_cost(); write_cost(); hitrate(); oltp()
print("\n".join(sorted(p.name for p in OUT.iterdir())))
