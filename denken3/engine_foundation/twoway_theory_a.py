"""Worked routes for original electrostatics and magnetism cases.

Inputs are trusted, exact Term values, in the units of full_families.SPEC.
Nothing in this module reads a source document or parses a stored solution.
The caller binds the displayed case, independently verified answer and key.
"""
import sympy as sp

from .practical_working import T, Term


KINDS = frozenset({
    "cap_dielectric_voltage", "cap_series_parallel_v", "flux_ramp_emf",
    "motional_emf", "solenoid_inductance", "series_aiding_inductance",
    "magnetic_circuit_current", "coulomb_equilibrium_dist",
})
_MILLI = sp.Rational(1, 1000)
_CENTI = sp.Rational(1, 100)
_MU0 = Term(4 * sp.pi / 10**7, "4π×10⁻⁷", 2)


def _layer(v, Lesson):
    er1, er2, d1, d2, voltage = v
    l = Lesson(
        "厚さだけでなく、第1層と第2層の比誘電率も見る。",
        "各層の厚さをその比誘電率で割る。第1層の値を二層の合計で割り、全電圧を掛ける。",
        "厚さをそろえれば、両方とも mm のまま比を取れる。",
        "同じ面積を通る二層で、境目に外から電荷を置かない平行平板のモデル。",
        "厚さをそのまま比べたり、厚さに比誘電率を掛けたりしない。",
        "電圧は厚い層ほど大きく分かれるが、比誘電率が大きい層では同じ厚さでも電圧の落ち方が小さい。",
    )
    h1 = l.line("a1", "第1層の厚さを比誘電率で割った値", d1 / er1, "mm")
    h2 = l.line("a2", "第2層の厚さを比誘電率で割った値", d2 / er2, "mm")
    r = l.line("r", "全電圧のうち第1層が受け持つ割合", h1 / (h1 + h2), "")
    return l, l.line("V1", "第1層に掛かる電圧", voltage * r, "V"), 1


def _cap_combined(v, Lesson):
    c1, c2, c3, voltage = v
    l = Lesson(
        "C2・C3 の並列部に C1 が直列接続された回路で、問われているのが「並列部の端子電圧 Vp」であることを確認する。",
        "並列部の合成容量 Cp ＝ C2 ＋ C3 を先に求め、直列分圧比 C1 ÷ (C1 ＋ Cp) を電源電圧 E に掛けて Vp [V] を出す。",
        "容量はすべて µF のまま扱え、µF × V ＝ µC、µC ÷ µF ＝ V となって単位換算なしで V が求まる。",
        "すべてのコンデンサが無充電の状態から直流電圧を加え、定常状態に達した直並列接続の場合。",
        "①並列部 C2・C3 を直列合成の積÷和で計算したり、C3 を無視して C2 だけで分圧しない（並列は単純和 Cp ＝ C2＋C3）。②C1 側の電圧 E×Cp÷(C1＋Cp) を誤って選ばない。③電源電圧を均等に半分（E÷2）としない。",
        "並列の2枚（C2・C3）は同じ端子電圧 Vp で電荷を分け合うため1枚の合成容量 Cp ＝ C2＋C3 にまとめられ、C1 と Cp の直列回路では容量が小さい側ほど大きな電圧を受け持つ。",
    )
    cp = l.line("Cp", "並列の二つを一つにした容量", c2 + c3, "µF", step_text="並列接続の C2 と C3 を足し合わせ、並列部の合成容量 Cp [µF] を求める。")
    ce = l.line("Ce", "二つになった回路を直列合成した容量", c1 * cp / (c1 + cp), "µF", step_text="C1 と並列部 Cp の直列合成容量 Ce [µF] を積÷和で求める。")
    q = l.line("Q", "並列部にたまる電荷の合計", ce * voltage, "µC", step_text="回路全体の合成容量 Ce [µF] に電源電圧 [V] を掛け、直列部に共通の電荷 Q [µC] を求める。")
    return l, l.line("Vp", "並列部の両端の電圧", q / cp, "V", step_text="電荷 Q [µC] を並列部合成容量 Cp [µF] で割り、並列部の端子電圧 Vp [V] を求める。"), 1


def _flux_ramp(v, Lesson):
    n, flux, elapsed = v
    if n.value.is_Integer is not True:
        raise ValueError("HOLD:2WAY_PARAMETERS")
    l = Lesson(
        "磁束は一巻あたりの値か、全巻ぶんの値かを見る。",
        "一巻あたりの磁束の変化を所要時間で割り、巻数を掛ける。",
        "mWb と ms の m は打ち消し合う。mWb ÷ ms は V。",
        "各巻に同じ磁束が通り、磁束が一定の割合で増えるときの大きさを求める。",
        "初めと終わりの平均ではなく、その差を時間で割る。向きは今回は問われていない。",
        "一定の時間で多くの磁束が変化するほど、一巻に生まれる電圧が大きくなる。同じ向きに並ぶ巻数ぶんだけ、それが足される。",
    )
    phi = l.line("Ψ", "全部の巻について足した磁束の変化量", n * flux, "mWb")
    return l, l.line("e", "一回の変化時間あたりの起電力の大きさ", phi / elapsed, "V"), 1


def _motional(v, Lesson):
    fluxdensity, length, speed = v
    l = Lesson(
        "磁界と移動方向と導体が互いに直角なら、角度補正なしでよい。",
        "磁束密度・速さ・導体の全長を掛ける。",
        "mT と m/s と m を使えば mV。cm を 100 で割って m にする。",
        "一様な磁界中で直線導体を動かし、導体・磁界・速度が互いに直角のとき。",
        "導体の中央から片端までではなく、両端の間の全長を使う。",
        "動く導体の電荷は片方へ押され、両端に電位差が生まれる。電圧は距離が長いほど大きい。",
    )
    m = l.line("ℓm", "メートルに直した導体の長さ", length / 100, "m")
    f = l.line("El", "導体に沿う一メートルあたりの電圧", fluxdensity * speed, "mV/m")
    return l, l.line("e", "両端に生まれる起電力の大きさ", f * m, "mV"), _MILLI


def _solenoid(v, Lesson):
    length, area, relative, turns = v
    if turns.value.is_Integer is not True:
        raise ValueError("HOLD:2WAY_PARAMETERS")
    l = Lesson(
        "環状鉄心の平均磁路長 ℓ [cm]・断面積 A [cm²]・比透磁率 μr・巻数 N の4つが与えられ、自己インダクタンス L を求める点を確認する。",
        "ℓ [cm]→m（÷100）、A [cm²]→m²（÷10000）にそろえ、鉄心の透磁率 μ ＝ μr×μ0 を用いて L ＝ μ×A×N² ÷ ℓ [H]（1 H 未満は ×1000 で mH 表示）を求める。",
        "(H/m) × m² ÷ m ＝ H と次元が一致する。面積の cm²→m² は ÷10000（10⁻⁴ 倍）、長さの cm→m は ÷100（10⁻² 倍）を区別する。",
        "一様に巻いた環状鉄心で、比透磁率 μr が一定であり漏れ磁束を無視できる場合。",
        "①巻数 N の1乗ではなく2乗（N²）にする。②比透磁率 μr や真空の透磁率の係数 4π を掛け忘れない。③cm²→m² を cm→m と同じ ÷100 にして100倍ズレさせない。④求めた H を 2 倍したり単位接頭語（mH/µH）の換算を誤らない。",
        "巻数 N を増やすと磁束を作る起磁力と、その磁束を受け取る鎖交巻数の両方が N に比例するため、自己インダクタンス L ＝ N²/Rm は巻数の2乗に比例する。",
    )
    a = l.line("Am", "平方メートルに直した鉄心の断面積", area / 10000, "m²", step_text="1 m² ＝ 10000 cm² より、鉄心の断面積 [cm²] を 10000 で割って Am [m²] に換算する。")
    m = l.line("ℓm", "メートルに直した鉄心内の磁路長", length / 100, "m", step_text="1 m ＝ 100 cm より、平均磁路長 [cm] を 100 で割って ℓm [m] に換算する。")
    mu = l.line("μ", "鉄心の透磁率 μr×μ0", relative * _MU0, "H/m", step_text="真空の透磁率 μ0 ＝ 4π×10⁻⁷ H/m に比透磁率 μr を掛け、鉄心の透磁率 μ [H/m] を求める。")
    rm = l.line("Rm", "磁気回路の磁気抵抗 ℓm÷(μ×Am)", m / (mu * a), "1/H", step_text="磁路長 ℓm [m] を μ×Am で割り、環状鉄心の磁気抵抗 Rm [1/H] を求める。")
    return l, l.line("L", "電流に対する全巻の磁束の結びつきを表す自己インダクタンス", turns.sq() / rm, "H", step_text="巻数の2乗 N² を磁気抵抗 Rm で割り、自己インダクタンス L [H]（1 H 未満は mH 換算）を求める。"), 1


def _aiding(v, Lesson):
    l1, l2, coupling = v
    if not 0 <= coupling.value <= 100:
        raise ValueError("HOLD:2WAY_PARAMETERS")
    l = Lesson(
        "巻線のつなぎ方が、磁束を強める向きかを確認する。",
        "二つの自己インダクタンスの積の平方根に結合係数を掛け、その二倍を自己インダクタンスの和に足す。",
        "mH 同士なら、積の平方根も mH。結合係数の % は 100 で割る。",
        "直列に同じ電流が流れ、互いの磁束を強める和動接続の場合。",
        "結合分は片側だけではない。二つの巻線がお互いに受ける分を一つずつ足す。",
        "一方のコイルが作る磁束はもう一方にも届く。双方が相手から受け取る分を、各コイル自身の分に加える。",
    )
    k = l.line("k", "小数に直した結合係数", coupling / 100, "")
    m = l.line("M", "相手の巻線の電流が自分の巻線に及ぼす分", k * (l1 * l2).root(), "mH")
    z = l.line("Lsum", "各巻線自身のインダクタンスの合計", l1 + l2, "mH")
    return l, l.line("L", "二つの巻線の結合分を含む合成インダクタンス", z + T(2) * m, "mH"), _MILLI


def _air_gap(v, Lesson):
    core, relative, gap, turns, fluxdensity = v
    if turns.value.is_Integer is not True:
        raise ValueError("HOLD:2WAY_PARAMETERS")
    l = Lesson(
        "環状鉄心（磁路長 ℓc [cm]・比透磁率 μr）と空隙（幅 ℓg [mm]・比透磁率 1）が直列の磁気回路を成し、共通の磁束密度 B [mT] を作る励磁電流 I [A] が問われている点を確認する。",
        "B [mT]→T（÷1000）、ℓc [cm]→m（÷100）、ℓg [mm]→m（÷1000）にそろえ、鉄心起磁力 Fc ＝ B×ℓc÷(μ0×μr) と空隙起磁力 Fg ＝ B×ℓg÷μ0 の和を巻数 N で割る（I ＝ (Fc＋Fg)÷N）。",
        "1 m ＝ 100 cm ＝ 1000 mm、1 T ＝ 1000 mT に先に統一すれば、B÷μ による磁界 [A/m] × 磁路長 [m] がそのまま起磁力 [A・巻（AT）] になる。",
        "鉄心部と空隙部の断面積が等しく、漏れ磁束および空隙端での磁束の広がり（端効果）を無視できる直列磁気回路の場合。",
        "①鉄心分 Fc を無視して空隙 Fg だけで計算したり、逆に空隙 Fg を無視して鉄心だけで計算しない（必ず Fc＋Fg を足す）。"
        "②空隙は空気（比透磁率 1）なので空隙側まで μr で割らない。逆に鉄心側の μr で割り忘れない。"
        "③ℓc [cm]（÷100）と ℓg [mm]（÷1000）の桁違いや係数 2 倍・1/2 倍のミスに注意する。",
        "同じ磁束密度 B を通すとき、透磁率が大きい鉄心部よりも透磁率が μ0 しかない短い空隙部の方が大きな起磁力を要する。アンペールの周回則 NI ＝ Fc ＋ Fg から両者の起磁力を足して巻数で割れば励磁電流 I が求まる。",
    )
    b = l.line("B", "Tに換算した共通の磁束密度", fluxdensity / 1000, "T", step_text="1 T ＝ 1000 mT の単位換算として、磁束密度 [mT] を 1000 で割り B [T] にそろえる。")
    c = l.line("ℓc", "mに換算した鉄心部の平均磁路長", core / 100, "m", step_text="1 m ＝ 100 cm より、鉄心部の平均磁路長 [cm] を 100 で割り ℓc [m] に換算する。")
    g = l.line("ℓg", "mに換算した空隙部の幅", gap / 1000, "m", step_text="1 m ＝ 1000 mm より、空隙幅 [mm] を 1000 で割り ℓg [m] に換算する。")
    mu = l.line("μc", "鉄心部の透磁率 μ0×μr", _MU0 * relative, "H/m", step_text="真空の透磁率 μ0 ＝ 4π×10⁻⁷ H/m に比透磁率 μr を掛け、鉄心の透磁率 μc [H/m] を求める。")
    nc = l.line("Fc", "鉄心部に必要な起磁力", b * c / mu, "A・巻", step_text="鉄心内の磁界 Hc ＝ B÷μc に磁路長 ℓc を掛け、鉄心部の起磁力 Fc [A・巻] を求める。")
    ng = l.line("Fg", "空隙部に必要な起磁力", b * g / _MU0, "A・巻", step_text="空隙内の磁界 Hg ＝ B÷μ0（比透磁率 1）に空隙幅 ℓg を掛け、空隙部の起磁力 Fg [A・巻] を求める。")
    l.line("Ftot", "磁気回路全体の合計起磁力 Fc＋Fg", nc + ng, "A・巻", step_text="アンペールの周回則により鉄心起磁力 Fc と空隙起磁力 Fg を合計し、総起磁力 Ftot [A・巻] を確認する。")
    return l, l.line("I", "コイルに流す励磁電流", (nc + ng) / turns, "A", step_text="総起磁力 (Fc ＋ Fg) をコイルの巻数で割り、必要な励磁電流 I [A] を求める。"), 1


def _field_balance(v, Lesson):
    q1, ratio_root, distance = v
    l = Lesson(
        "二つとも正の電荷で、求める距離は第1の電荷から測る。",
        "電荷比の平方根を求め、電荷間の距離を 1 とその比の和で割る。",
        "電荷は µC のまま比に取れる。距離は cm のまま計算してよい。",
        "他に電荷がない真空中で、二つの正電荷を結ぶ線分の内側を考える。",
        "比をそのまま使わず平方根を取る。電界が打ち消し合う点は電荷が小さい側に寄る。",
        "強いほうの電荷からは遠く、弱いほうには近づくと、逆向きの電界の大きさがそろう。距離の二乗で弱まるので、距離の比は電荷の比の平方根になる。",
    )
    # SPEC encodes sqrt(q2/q1); recover the exact q2 printed to the learner.
    q2 = T(q1.value * ratio_root.value**2)
    ratio = l.line("k", "第1側の距離に対する第2側の距離の倍率", (q2 / q1).root(), "")
    total = l.line("u", "第1側を一つ分としたときの全体の比の和", T(1) + ratio, "")
    return l, l.line("x", "第1の電荷から打ち消し点までの距離", distance / total, "cm"), _CENTI


_PLANS = {
    "cap_dielectric_voltage": (5, _layer),
    "cap_series_parallel_v": (4, _cap_combined),
    "flux_ramp_emf": (3, _flux_ramp),
    "motional_emf": (3, _motional),
    "solenoid_inductance": (4, _solenoid),
    "series_aiding_inductance": (3, _aiding),
    "magnetic_circuit_current": (5, _air_gap),
    "coulomb_equilibrium_dist": (3, _field_balance),
}


def plan(k, v, Lesson):
    if k not in _PLANS:
        raise ValueError("HOLD:2WAY_FAMILY")
    n, builder = _PLANS[k]
    if len(v) != n or any(
        not isinstance(x, Term) or x.value.is_Rational is not True
        or (x.value < 0 if k == "series_aiding_inductance" and i == 2 else x.value <= 0)
        for i, x in enumerate(v)
    ):
        raise ValueError("HOLD:2WAY_PARAMETERS")
    return builder(v, Lesson)
