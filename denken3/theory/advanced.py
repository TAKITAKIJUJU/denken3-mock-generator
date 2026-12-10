"""Theory variants that require selecting a model before substituting values."""

from xml.etree.ElementTree import Element, SubElement, tostring

import sympy as sp

from .numeric import Part, Recipe, mistake, pick


ADVANCED = {
    "charge-sharing-loss": Recipe("electrostatics", "isolated-charge-and-energy",
        "容量 {c} μF のコンデンサを {v} V に充電して電源を切り離した。未充電の {d} μF のコンデンサを、"
        "有限の抵抗を介して同極性で並列に接続した。漏れと放射を無視し、十分時間が経過した。",
        {"c": (6, 8, 10, 12), "v": (10, 14, 18, 24), "d": (3, 5, 7, 9)},
        lambda c, v, d: (c*d*v**2/(2*(c+d)),),
        (Part("heat", "接続時から定常状態までに抵抗で失われたエネルギーに最も近い値はどれか。", "uJ",
              r"E_R=E_i-E_f",
              "接続後も二つの極板にある総電荷を保つ。共通電圧から両方の蓄積エネルギーを求め、接続前との差を取る。",
              (mistake("all-stored", "電荷の再分配後に残るエネルギーを無視した値。", lambda p, x: p["c"]*p["v"]**2/2),
               mistake("remaining", "失われた分ではなく接続後の蓄積分を求めた値。", lambda p, x: p["c"]*p["v"]**2/2-x),
               mistake("held-voltage", "未充電側にも充電前の電圧がかかると仮定した値。", lambda p, x: p["d"]*p["v"]**2/2),
               mistake("two-intervals", "同じ過渡の損失を二度加えた値。", lambda p, x: 2*x))),)),
    "coupled-ramp-heat": Recipe("electromagnetism", "flux-rate-to-load-heating",
        "相互インダクタンス {m} mH の二つのコイルがある。一次電流が {d} A だけ、{t} ms の間に"
        "直線的に増加する。二次側は抵抗 {r} Ω で閉じる。二次側の時定数は増加期間に比べて十分小さく、端点の過渡と巻線抵抗は無視する。",
        {"m": (2, 3, 4), "d": (3, 5, 7), "t": (10, 12, 15), "r": (2, 4, 6)},
        lambda m, d, t, r: (m**2*d**2/(r*t),),
        (Part("heat", "増加期間に二次の抵抗が発生する熱量に最も近い値はどれか。", "mJ",
              r"E_R=\frac{e^2}{R}\Delta t",
              "一次電流の変化率から二次の起電力を求める。直線ランプの期間には二次電圧が一定なので、その期間の抵抗電力を積算する。",
              (mistake("average-current", "二次電流もゼロから直線的に増えるとした値。", lambda p, x: x/3),
               mistake("half-time", "加熱期間を半分とした値。", lambda p, x: x/2),
               mistake("resistance-numerator", "電圧から電力を求めるとき抵抗を掛けた値。", lambda p, x: x*p["r"]**2),
               mistake("rate-period", "変化時間による起電力の換算を省いた値。", lambda p, x: x*p["t"]**2))),)),
    "loaded-source-inference": Recipe("dc", "infer-source-before-predicting",
        "ある線形な直流二端子回路の開放電圧は {e} V である。{r} Ω の負荷をつなぐと端子電圧は {u} V"
        " になった。等価電源と直列の内部抵抗で表せるとし、負荷を {s} Ω に取り替える。",
        {"e": (18, 24, 30), "r": (4, 6, 8), "u": (6, 8, 10), "s": (3, 5, 7)},
        lambda e, r, u, s: (e/(s+r*(e-u)/u),),
        (Part("replacement-current", "取り替えた負荷を流れる電流に最も近い値はどれか。", "A",
              r"I=\frac{E}{R_{\mathrm{int}}+R_L}",
              "最初の負荷で流れた電流と内部電圧降下から内部抵抗を同定し、取り替えた負荷との直列回路に適用する。",
              (mistake("ideal-source", "内部抵抗を無視した値。", lambda p, x: p["e"]/p["s"]),
               mistake("old-terminal", "交換後も端子電圧が以前と同じとした値。", lambda p, x: p["u"]/p["s"]),
               mistake("old-load", "最初の負荷の電流を答えた値。", lambda p, x: p["u"]/p["r"]),
               mistake("short-circuit", "交換後の抵抗を短絡と扱った値。", lambda p, x: p["e"]*p["u"]/(p["r"]*(p["e"]-p["u"]))))),)),
    "bridge-rebalanced": Recipe("dc", "null-topology-and-loading",
        "直流 {v} V を二つの分圧枝に並列に加える。左枝の電源正極側は {a} Ω、負極側は {b} Ω、"
        "右枝の正極側は {c} Ω、負極側は可変抵抗である。両中点を結ぶ検流計の指示がゼロになるよう調整する。",
        {"v": (12, 18, 24), "a": (2, 3, 4), "b": (5, 6, 7), "c": (3, 5, 9)},
        lambda v, a, b, c: (v/(c+c*b/a),),
        (Part("right-branch", "平衡時に右枝を流れる電流に最も近い値はどれか。", "A",
              r"I_R=\frac{V}{R_{\mathrm{upper}}+R_{\mathrm{lower}}}",
              "検流計がゼロなら中点電位が等しく、中点を結ぶ枝の電流はゼロ。分圧条件で可変抵抗を決めた後、右枝だけの電流を求める。",
              (mistake("left-branch", "左枝の電流を答えた値。", lambda p, x: p["v"]/(p["a"]+p["b"])),
               mistake("source-current", "電源から流れる両枝の合計電流を求めた値。", lambda p, x: x+p["v"]/(p["a"]+p["b"])),
               mistake("ratio-reversed", "平衡式で可変抵抗の比を逆にした値。", lambda p, x: p["v"]/(p["c"]*(1+p["a"]/p["b"]))),
               mistake("upper-only", "可変抵抗を短絡と扱った値。", lambda p, x: p["v"]/p["c"]))),)),
    "ac-compensation": Recipe("ac", "signed-reactive-and-apparent-power",
        "単相負荷に実効値 {v} V の電圧が加わり、有効電力は {p} W、無効電力は遅れ {q} var である。"
        "進み {c} var の理想コンデンサを負荷と並列に加え、電源電圧は一定とする。",
        {"v": (100, 120, 150), "p": (180, 240, 360), "q": (180, 240, 300), "c": (100, 150, 320, 400)},
        lambda v, p, q, c: (sp.sqrt(p*p+(q-c)**2)/v,),
        (Part("source-current", "追加後の電源電流の実効値に最も近い値はどれか。", "A",
              r"I=\frac{\sqrt{P^2+Q_{\mathrm{net}}^2}}{V}",
              "進みと遅れを符号付きで合成する。補償が過剰なら残差の符号が反転するが、電流の大きさは複素電力の絶対値で決まる。",
              (mistake("same-sign", "進みと遅れの無効電力を同符号で加えた値。", lambda p, x: sp.sqrt(p["p"]**2+(p["q"]+p["c"])**2)/p["v"]),
               mistake("scalar-current", "有効分と無効分の電流を同相として扱った値。", lambda p, x: (p["p"]+abs(p["q"]-p["c"]))/p["v"]),
               mistake("unity", "補償量に関係なく力率が1になるとした値。", lambda p, x: p["p"]/p["v"]),
               mistake("unchanged", "コンデンサを追加する前の電源電流。", lambda p, x: sp.sqrt(p["p"]**2+p["q"]**2)/p["v"]))),)),
    "delta-open-branch": Recipe("three-phase", "fault-topology-phase-current",
        "線間電圧 {v} V の理想三相電源に対し、AB、BC、CA間それぞれに {r} Ω の抵抗がつながっていた。"
        "抵抗BCだけが断線し、電源の各線と他の抵抗は接続されたままである。",
        {"v": (120, 180, 240), "r": (10, 12, 20)},
        lambda v, r: (v/r,),
        (Part("line-b", "断線後に電源からB線へ流れ出す電流の実効値の大きさに最も近い値はどれか。", "A",
              r"I_B=|I_{BA}|",
              "断線後にB端子につながる負荷枝を数える。残った抵抗には理想電源の線間電圧が引き続き加わる。",
              (mistake("balanced-current", "断線後も平衡Δの線電流式を適用した値。", lambda p, x: sp.sqrt(3)*x),
               mistake("isolated-line", "枝の断線をB線全体の開放とみなした値。", lambda p, x: 0),
               mistake("series-path", "残る二抵抗をB線から直列とみなした値。", lambda p, x: x/2),
               mistake("star-voltage", "残った抵抗が相電圧を受けるとした値。", lambda p, x: x/sp.sqrt(3)))),)),
    "asymmetric-delta-line": Recipe("three-phase", "combine-unequal-delta-branches",
        "線間電圧 {v} V の理想平衡三相電源にΔ結線の抵抗負荷をつないだ。AB間は {a} Ω、BC間は {b} Ω、"
        "CA間は {c} Ω である。電源電圧は実効値とする。",
        {"v": (120, 180, 240), "a": (10, 15, 20), "b": (12, 18, 24), "c": (8, 14, 22)},
        lambda v, a, b, c: (v*sp.sqrt(1/a**2+1/b**2+1/(a*b)),),
        (Part("line-b", "B線の電流の実効値に最も近いものはどれか。", "A", r"I_B=|I_{BA}+I_{BC}|",
              "Bから出る二つの枝を選び、それぞれの枝電流を求める。両枝の向きをBから外向きに揃えたフェーザの間の角は60°なので、ベクトルとして加える。",
              (mistake("scalar-sum", "位相差を無視して大きさを足した値。", lambda p, x: p["v"]*(1/p["a"]+1/p["b"])),
               mistake("wrong-angle", "枝の向きを揃えず、120°差のまま加えた値。", lambda p, x: p["v"]*sp.sqrt(1/p["a"]**2+1/p["b"]**2-1/(p["a"]*p["b"]))),
               mistake("single-branch", "Bから出ていく一方の枝だけを使った値。", lambda p, x: p["v"]/p["b"]),
               mistake("wrong-terminal", "Bに接続されない枝を使った値。", lambda p, x: p["v"]*sp.sqrt(1/p["a"]**2+1/p["c"]**2+1/(p["a"]*p["c"]))))),)),
    "rc-polarity-switch": Recipe("transient", "initial-state-and-zero-crossing",
        "時刻0の直前、コンデンサの端子電圧（上端から下端を引いた値）は、正の基準電圧の2倍である。"
        "時刻0に、下端を基準として上端を抵抗 {r} kΩ 経由で基準電圧と大きさが等しく極性が反対の電源に接続する。"
        "容量は {c} μF、下端は0 Vのままとする。ln 3 = 1.099 としてよい。",
        {"r": (2, 3, 5), "c": (8, 12, 16)},
        lambda r, c: (sp.Rational(1099, 1000)*r*c,),
        (Part("crossing", "端子電圧が最初に0 Vになる時刻に最も近い値はどれか。", "ms", r"t=RC\ln 3",
              "コンデンサの初期電圧は連続し、終値は負の基準電圧になる。終値からの偏差を指数減衰させ、零電位との交点を求める。",
              (mistake("half-life", "初期偏差の半減時刻とみなした値。", lambda p, x: sp.Rational(693, 1000)*p["r"]*p["c"]),
               mistake("one-tau", "零を横切る時刻を時定数とみなした値。", lambda p, x: p["r"]*p["c"]),
               mistake("wrong-limit", "初期値と負の終値を個別に減衰させた値。", lambda p, x: 2*x),
               mistake("ratio-as-time", "偏差の比を対数にせず掛けた値。", lambda p, x: 3*p["r"]*p["c"]))),)),
    "voltmeter-loading-error": Recipe("measurement", "instrument-inserts-a-load",
        "直流 {v} V の理想電源に上側 {a} kΩ と下側 {b} kΩ の抵抗の分圧器をつないだ。"
        "内部抵抗 {m} kΩ の電圧計で下側抵抗の電圧を測る。",
        {"v": (12, 18, 24), "a": (2, 4, 6), "b": (3, 5, 8), "m": (5, 9, 12)},
        lambda v, a, b, m: (v*b/(a+b)-v/(1+a/b+a/m),),
        (Part("decrease", "電圧計をつなぐと、つなぐ前の下側抵抗の電圧から何V低下するか。最も近い値を選べ。", "V",
              r"\Delta V=V_{\mathrm{open}}-V_{\mathrm{meas}}",
              "測定前後の回路を分ける。電圧計は下側抵抗へ並列に加わり、節点の電流配分が変わる。",
              (mistake("no-loading", "電圧計の抵抗が無限大とみなした値。", lambda p, x: 0),
               mistake("measured-voltage", "低下分ではなく測定時の指示電圧を求めた値。", lambda p, x: p["v"]/(1+p["a"]/p["b"]+p["a"]/p["m"])),
               mistake("undisturbed-voltage", "低下分ではなく測定前の電圧を求めた値。", lambda p, x: p["v"]*p["b"]/(p["a"]+p["b"])),
               mistake("twice-loading", "両側の電圧降下の変化を重複して加えた値。", lambda p, x: 2*x))),)),
    "opamp-saturation-criterion": Recipe("electronics", "feedback-regime-or-rail",
        "反転増幅器の非反転入力は接地され、正の入力 {v} V は {g} kΩ を介して反転入力に接続される。"
        "帰還抵抗は {f} kΩ。演算増幅器の出力は ±{l} V で制限される。飽和しない範囲で理想とし、"
        "飽和時の出力は該当する制限電圧とする。",
        {"v": (2, 3, 4, 6), "g": (2, 4), "f": (5, 7, 9), "l": (5, 8, 12)},
        lambda v, g, f, l: (max(-l, -v*f/g),),
        (Part("limit-checked-output", "接地に対する出力電圧に最も近い値はどれか。", "V",
              r"V_o=\max(-V_{\mathrm{lim}},-V_i R_f/R_i)",
              "まず負帰還が線形に働くと仮定して出力を求める。その値が負側制限を超えるなら、線形モデルから飽和へ切り替える。",
              (mistake("polarity", "反転の符号を取り違えた値。", lambda p, x: -x),
               mistake("wrong-regime", "制限と線形出力の適用範囲を取り違えた値。", lambda p, x: min(-p["l"],-p["v"]*p["f"]/p["g"])),
               mistake("grounded-output", "仮想接地を出力端子に適用した値。", lambda p, x: 0),
               mistake("unity-inversion", "抵抗による利得を無視して反転した値。", lambda p, x: -p["v"]))),)),
    "floating-star-fault": Recipe("three-phase", "floating-neutral-after-open",
        "線間電圧 {v} V の理想三相電源に、A相 {a} Ω、B相 {b} Ω、C相も抵抗性のY負荷を接続した。"
        "中性点は電源と接続されていない。C相の負荷枝だけが開放した後のA・B相を考える。",
        {"v": (120, 180, 240), "a": (8, 12, 16), "b": (10, 14, 22)},
        lambda v, a, b: (v/(a+b), v*v*a/(a+b)**2),
        (Part("line-current", "A線の電流の実効値に最も近いものはどれか。", "A", r"I=\frac{V_{AB}}{R_A+R_B}",
              "中性点に電流の出口がないので、残った枝はA–B線間の直列経路になる。",
              (mistake("single-branch", "A相だけが線間電圧を受けるとした値。", lambda p, x: p["v"]/p["a"]),
               mistake("phase-voltage", "直列経路へ相電圧を印加した値。", lambda p, x: x/sp.sqrt(3)),
               mistake("parallel", "残る枝を並列に見た値。", lambda p, x: p["v"]*(1/p["a"]+1/p["b"])),
               mistake("open-all", "C相の開放で全経路が遮断されるとした値。", lambda p, x: 0))),
         Part("a-power", "A相抵抗だけが消費する有効電力に最も近いものはどれか。", "W", r"P_A=I^2R_A",
              "直列電流に対して対象抵抗で消費する有効電力を求める。",
              (mistake("total-power", "A相とB相の電力を足した値。", lambda p, x: x*(1+p["b"]/p["a"])),
               mistake("other-phase", "B相の電力を求めた値。", lambda p, x: x*p["b"]/p["a"]),
               mistake("peak-basis", "電流を波高値に換算して二乗した値。", lambda p, x: 2*x),
               mistake("phase-voltage", "相電圧を使った電力を求めた値。", lambda p, x: x/3))))),
    "separate-meter-adapters": Recipe("measurement", "infer-movement-and-design-adapters",
        "可動コイル形計器は最大目盛 {i} mA のときコイル端子間が {u} mV になる。"
        "電圧計用の直列抵抗と電流計用の並列抵抗を別々に1個ずつ設計し、測定モードに応じて対応する一方だけを接続する。"
        "電圧計のレンジは {v} V、電流計のレンジは {m} mA とする。",
        {"i": (2, 4, 5), "u": (40, 60, 80), "v": (2, 3, 5), "m": (30, 50, 100)},
        lambda i, u, v, m: ((1000*v-u)/i, u/(m-i)),
        (Part("series", "電圧計用の追加抵抗値に最も近いものはどれか。", "ohm", r"R_s=\frac{V-V_m}{I_m}",
              "最大目盛の電流がコイルと直列抵抗を通る。電源側電圧からコイル端子電圧を除いた分を追加抵抗に配分する。",
              (mistake("combined", "計器と抵抗の合成抵抗を求めた値。", lambda p, x: 1000*p["v"]/p["i"]),
               mistake("voltage-add", "コイルの電圧降下をレンジに加えた値。", lambda p, x: (1000*p["v"]+p["u"])/p["i"]),
               mistake("midrange", "最大目盛でなく電圧レンジの半分を使った値。", lambda p, x: (500*p["v"]-p["u"])/p["i"]),
               mistake("coil-only", "コイル内部抵抗をそのまま使った値。", lambda p, x: p["u"]/p["i"]))),
         Part("parallel", "電流計用の追加抵抗値に最も近いものはどれか。", "ohm", r"R_p=\frac{V_m}{I-I_m}",
              "並列の端子電圧はコイルと同じ。全電流からコイルに流れる分を除いて分流器の電流を得る。",
              (mistake("full-current", "全電流が分流器に流れると仮定した値。", lambda p, x: p["u"]/p["m"]),
               mistake("extra-current", "電流を引かず足した値。", lambda p, x: p["u"]/(p["m"]+p["i"])),
               mistake("coil-only", "コイルの抵抗値を分流器に使った値。", lambda p, x: p["u"]/p["i"]),
               mistake("split-voltage", "並列で分流器の端子電圧が半分になると仮定した値。", lambda p, x: x/2))))),
    "dielectric-two-boundaries": Recipe("electrostatics", "compare-charge-and-voltage-boundaries",
        "最初に極板間を真空（比誘電率1）とし、容量 {c} μF の同じコンデンサ2個を、同じ {v} V の理想直流電源でそれぞれ充電する。"
        "一方は電源の両端から切り離し、他方は接続を保つ。その後、両方の隙間を比誘電率 {k} の絶縁物で満たす。"
        "漏れ・端効果は無視し、挿入後の静電エネルギーを比べる。",
        {"c": (8, 12, 16), "v": (10, 12, 18), "k": (2, 3, 4)},
        lambda c, v, k: (v/k, c*v*v*(k-1/k)/2),
        (Part("isolated-voltage", "電源から切り離した方の挿入後の電圧に最も近い値を選べ。", "V", r"V_{\mathrm{iso}}=Q/C'",
              "切り離した方は電荷を保持する。新しい静電容量に合わせて端子電圧が変化する。",
              (mistake("voltage-held", "切離し側の端子電圧も電源で保持されるとした値。", lambda p, x: p["v"]),
               mistake("proportional", "電圧が容量に比例すると仮定した値。", lambda p, x: p["v"]*p["k"]),
               mistake("square-change", "誘電率を二度適用した値。", lambda p, x: x/p["k"]),
               mistake("offset-k", "新しい容量に元の容量を加えた値。", lambda p, x: p["v"]/(p["k"]+1)))),
         Part("energy-difference", "接続を保った方の挿入後の静電エネルギーから、切り離した方の挿入後の静電エネルギーを引いた値に最も近いものを選べ。", "uJ",
              r"\Delta E=\frac{C'}{2}(V^2-V_{\mathrm{iso}}^2)",
              "接続を保った方の電圧は電源で維持される。同じ新容量で、二つの端子電圧から個別にエネルギーを求めて差を取る。",
              (mistake("same-energy", "挿入後に双方で電荷も電圧も等しいと仮定した値。", lambda p, x: 0),
               mistake("connected-only", "差ではなく電源接続側の蓄積分を答えた値。", lambda p, x: p["c"]*p["v"]**2*p["k"]/2),
               mistake("isolated-only", "差ではなく電源切離し側の蓄積分を答えた値。", lambda p, x: p["c"]*p["v"]**2/(2*p["k"])),
               mistake("initial-baseline", "切離し側に挿入前のエネルギーを使った値。", lambda p, x: p["c"]*p["v"]**2*(p["k"]-1)/2))))),
}


UNITS = {
    "charge-sharing-loss": {"c": "uF", "v": "V", "d": "uF"},
    "coupled-ramp-heat": {"m": "mH", "d": "A", "t": "ms", "r": "ohm"},
    "loaded-source-inference": {"e": "V", "r": "ohm", "u": "V", "s": "ohm"},
    "bridge-rebalanced": {"v": "V", "a": "ohm", "b": "ohm", "c": "ohm"},
    "ac-compensation": {"v": "V", "p": "W", "q": "var", "c": "var"},
    "delta-open-branch": {"v": "V", "r": "ohm"},
    "asymmetric-delta-line": {"v": "V", "a": "ohm", "b": "ohm", "c": "ohm"},
    "rc-polarity-switch": {"r": "kOhm", "c": "uF"},
    "voltmeter-loading-error": {"v": "V", "a": "kOhm", "b": "kOhm", "m": "kOhm"},
    "opamp-saturation-criterion": {"v": "V", "g": "kOhm", "f": "kOhm", "l": "V"},
    "floating-star-fault": {"v": "V", "a": "ohm", "b": "ohm"},
    "separate-meter-adapters": {"i": "mA", "u": "mV", "v": "V", "m": "mA"},
    "dielectric-two-boundaries": {"c": "uF", "v": "V", "k": "1"},
}


def solve(name, p):
    """Recover the answer from conservation, node constraints or state laws."""
    x, y, t = sp.symbols("x y t", real=True)
    match name:
        case "charge-sharing-loss":
            final = _linear([(p["c"]+p["d"])*x-p["c"]*p["v"]], x)[0]
            # Integrate dissipation as the difference in the capacitor potentials
            # over the entire transferred charge.
            work = sp.integrate(p["v"]-t/p["c"]-t/p["d"], (t, 0, final*p["d"]))
            return (work,)
        case "coupled-ramp-heat":
            voltage = sp.diff(p["m"]*p["d"]*t/p["t"], t)
            current = _linear([voltage-p["r"]*x], x)[0]
            return (sp.integrate(voltage*current, (t, 0, p["t"])),)
        case "loaded-source-inference":
            resistance = _linear([p["e"]-p["u"]-x*p["u"]/p["r"]], x)[0]
            terminal = _linear([(p["e"]-y)/resistance-y/p["s"]], y)[0]
            return (terminal/p["s"],)
        case "bridge-rebalanced":
            return _linear([p["v"]-x*p["a"]-y*p["b"], x*p["a"]-t*p["c"], x-y], t, x, y)[:1]
        case "ac-compensation":
            i_load = sp.conjugate((p["p"]+sp.I*p["q"])/p["v"])
            i_c = sp.I*p["c"]/p["v"]
            return (sp.Abs(sp.simplify(i_load+i_c)),)
        case "delta-open-branch":
            phase_b = (-1-sp.I*sp.sqrt(3))/2
            voltage_ba = p["v"]*(phase_b-1)/sp.sqrt(3)
            return (sp.Abs(sp.simplify(voltage_ba/p["r"])),)
        case "asymmetric-delta-line":
            scale = p["v"]/sp.sqrt(3)
            phases = [scale, scale*(-1-sp.I*sp.sqrt(3))/2, scale*(-1+sp.I*sp.sqrt(3))/2]
            branch_ab = (phases[0]-phases[1])/p["a"]
            branch_bc = (phases[1]-phases[2])/p["b"]
            return (sp.Abs(sp.simplify(branch_bc-branch_ab)),)
        case "rc-polarity-switch":
            state = sp.Function("state")
            decay = sp.dsolve(sp.diff(state(t), t)+(state(t)+1)/(p["r"]*p["c"]),
                              ics={state(0): 2}).rhs
            roots = sp.solve(decay, t)
            if len(roots) != 1 or roots[0].is_positive is not True:
                raise ValueError("zero crossing is not unique")
            return (sp.expand_log(roots[0], force=True).subs(sp.log(3), sp.Rational(1099, 1000)),)
        case "voltmeter-loading-error":
            original, measured = _linear([(p["v"]-x)/p["a"]-x/p["b"],
                                          (p["v"]-y)/p["a"]-y/p["b"]-y/p["m"]], x, y)
            return (original-measured,)
        case "opamp-saturation-criterion":
            linear = _linear([p["v"]/p["g"]+x/p["f"]], x)[0]
            # With the negative rail forced, a positive inverting-node voltage
            # demands still lower output. That is the saturation consistency check.
            node = _linear([(p["v"]-y)/p["g"]+(-p["l"]-y)/p["f"]], y)[0]
            return (-p["l"] if node > 0 else linear,)
        case "floating-star-fault":
            neutral = _linear([(p["v"]-x)/p["a"]-x/p["b"]], x)[0]
            current = neutral/p["b"]
            return current, (p["v"]-neutral)*current
        case "separate-meter-adapters":
            return _linear([x*p["i"]+p["u"]-1000*p["v"], y*(p["m"]-p["i"])-p["u"]], x, y)
        case "dielectric-two-boundaries":
            capacitance = p["c"]*p["k"]
            isolated = _linear([x*capacitance-p["c"]*p["v"]], x)[0]
            difference = sp.integrate(t/capacitance, (t, p["c"]*p["v"], capacitance*p["v"]))
            return isolated, difference
        case _:
            raise ValueError("unknown conditional model")


def _linear(equations, *unknowns):
    matrix, rhs = sp.linear_eq_to_matrix(equations, unknowns)
    if matrix.rows != matrix.cols or matrix.det() == 0:
        raise ValueError("circuit equations do not determine a unique result")
    return tuple(matrix.inv()*rhs)


def diagram(name, inputs):
    """Show source-side topology and supplied values only."""
    if name not in {"bridge-rebalanced", "asymmetric-delta-line"}:
        return ""
    svg = Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 340 200")

    def draw(points):
        SubElement(svg, "polyline", points=" ".join(f"{x},{y}" for x, y in points),
                   stroke="black", fill="none")

    def label(x, y, text):
        SubElement(svg, "text", x=str(x), y=str(y), fill="black").text = text

    def box(x, y, width, height):
        SubElement(svg, "rect", x=str(x), y=str(y), width=str(width), height=str(height),
                   fill="white", stroke="black")

    if name == "bridge-rebalanced":
        draw([(78, 176), (78, 23), (232, 23), (232, 176), (78, 176)])
        draw([(78, 99), (232, 99)])
        SubElement(svg, "circle", cx="155", cy="99", r="14", fill="white", stroke="black")
        label(149, 104, "G")
        label(72, 18, "＋")
        label(72, 194, "−")
        for x, y, value in ((78, 40, str(inputs["a"])+" Ω"), (78, 122, str(inputs["b"])+" Ω"),
                            (232, 40, str(inputs["c"])+" Ω"), (232, 122, "可変")):
            box(x-8, y, 16, 31)
            label(x+14, y+20, value)
    else:
        draw([(50, 165), (170, 29), (290, 165), (50, 165)])
        label(30, 184, "A")
        label(164, 20, "B")
        label(294, 184, "C")
        for x, y, value in ((88, 102, inputs["a"]), (218, 102, inputs["b"]), (155, 156, inputs["c"])):
            box(x, y, 32, 17)
            label(x+3, y+13, f"{value} Ω")
    return tostring(svg, encoding="unicode")
