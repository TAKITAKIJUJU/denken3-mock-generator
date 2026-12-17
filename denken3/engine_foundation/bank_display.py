"""Public projection and exact six-significant-digit display for theory fixtures."""
from decimal import Decimal
from fractions import Fraction
import re
import sympy as sp

UNITS = dict(vin="V", rail="V", vcc="V", vbe="V", vs="V", vz="V",
             rin="Ω", rf="Ω", rb="Ω", rc="Ω", r1="Ω", r2="Ω", re="Ω", rs="Ω", rl="Ω",
             beta="1", pmax="W", r_ohm="Ω", l_h="H", c_f="F", omega_rad_s="rad/s", v_rms="V")
TARGETS = {
    "length_m": ("長さ", "m"), "s_va": ("皮相電力", "VA"),
    "inductance_h": ("自己インダクタンス", "H"),
    "gain": ("符号付き電圧利得", "1"), "vout": ("接地基準の出力電圧", "V"),
    "iin": ("入力電圧源から増幅回路へ流れる電流", "A"),
    "ib": ("ベース電流", "A"), "ic": ("コレクタ電流", "A"),
    "vce": ("コレクタ・エミッタ間電圧", "V"), "iz": ("ツェナーダイオード電流", "A"),
    "il": ("負荷抵抗電流", "A"), "is": ("電源から流れ出す全電流", "A"),
    "pz": ("ツェナーダイオードの消費電力", "W"),
    "z_ohm": ("端子から見た複素インピーダンス", "Ω"),
    "i_rms_a": ("電源から流れ出す電流の実効値の大きさ", "A"),
    "p_w": ("回路全体の有効電力", "W"), "q_var": ("回路が吸収する無効電力（遅れを正）", "var"),
    "pf": ("力率の大きさ", "1"), "f0_hz": ("並列共振の周波数", "Hz"),
}
KINDS = {
 "opamp_inv": ("反転増幅回路","理想オペアンプを線形領域で使う。非反転入力を接地し、入力源から反転入力に rin、出力から反転入力に rf を接続する。電源は ±rail。"),
 "opamp_noninv": ("非反転増幅回路","入力を＋端子で直接受ける理想増幅段を考える。出力を rf と rin で接地まで分圧し、その中点を−端子に戻す。帰還によって中点は入力と同電位になるが、入力源は分圧器へ直接接続されていない。上下の電源電位は ±rail とし、飽和しない。"),
 "npn_fixed": ("NPN固定バイアス","エミッタ接地。vcc からベースに rb、vcc からコレクタに rc を接続する。順方向能動領域で vbe と直流電流増幅率 beta は一定とする。"),
 "npn_divider": ("NPN分圧バイアス","ベースの分圧は上側が r1、接地側が r2。コレクタは rc を介し vcc に接続し、エミッタは re で接地する。分圧器を流れる電流にはベースの負荷を含め、順方向能動領域で vbe と beta は一定とする。"),
 "zener": ("ツェナー定電圧回路","vs と直列抵抗 rs で出力節点を給電し、負荷 rl とツェナーダイオードを出力と接地の間に並列接続する。カソードが出力側。逆方向定電圧モデルで vz にクランプし、許容消費電力は pmax。"),
 "parallel_rlc": ("並列RLC回路","同じ二端子間に抵抗・コイル・コンデンサをそれぞれ接続する。損失は抵抗だけにあり、交流電源は位相0°の実効値で、時間規約は exp(+jωt) とする。"),
 "series_rl_parallel_c": ("直並列 (R–L)∥C 回路","抵抗とコイルを直列にした枝に、コンデンサだけの枝を並列接続する。交流電源は位相0°の実効値で、時間規約は exp(+jωt) とする。"),
 "series_rc_parallel_l": ("直並列 (R–C)∥L 回路","抵抗とコンデンサを直列にした枝に、コイルだけの枝を並列接続する。交流電源は位相0°の実効値で、時間規約は exp(+jωt) とする。"),
 "parallel_resonance": ("並列共振回路","抵抗・コイル・コンデンサはそれぞれ同じ二端子に接続し、抵抗以外の損失は無視する。電源電圧 v_rms は周波数を変えても一定とする。示した回路の並列共振について問う。"),
}
QUESTIONS = {
 "gain":"入力を基準に位相の反転も区別して、出力との電圧比を選べ。",
 "vout":"負荷をつながない。接地に対して出力端の電位はどれか。",
 "iin":"分岐後の帰還電流とは区別し、入力電圧源が供給する電流を選べ。",
 "ib":"ベース端へ流れ込む電流を求めよ。電源が回路全体に供給する電流ではない。",
 "ic":"コレクタ端へ入る枝電流を求めよ。エミッタに流れる電流と区別すること。",
 "vce":"コレクタの絶対電位ではなく、エミッタを基準にしたコレクタ電位を選べ。",
 "iz":"負荷側に流れる分を除き、定電圧素子だけに流れる電流を選べ。",
 "il":"クランプが成立しているとき、負荷抵抗だけに流れる電流を求めよ。",
 "is":"負荷と定電圧素子に分かれる手前で、電源側の電流計に表れる値を選べ。",
 "pz":"許容電力の値そのものではなく、定電圧素子が動作時に消費する電力を求めよ。",
 "z_ohm":"電源端子から見た電圧と電流の複素比を、分母に j が残らない直交形式で選べ。",
 "i_rms_a":"個々の枝電流の大きさの和ではない。電源端子で測る電流の実効値を求めよ。",
 "p_w":"一周期平均で回路に入る正味の電力はどれか。無効成分や皮相電力と区別せよ。",
 "q_var":"エネルギーが往復する成分の電力を、受動符号規約の符号を付けて選べ。",
 "pf":"有効電力が皮相電力に占める割合を選べ。遅れ・進みの符号は付けない。",
 "f0_hz":"電源電流と電圧の位相差がなくなる周波数を Hz で求めよ。",
}
_PAT = re.compile(r"-?[0-9]{1,18}(?:/[1-9][0-9]{0,17})?", re.ASCII)


def check_params(params):
    if type(params) is not dict or not 1 <= len(params) <= 12:
        raise ValueError("missing or invalid parameters")
    for k,v in params.items():
        if k not in UNITS or type(v) not in (str,int) or not _PAT.fullmatch(str(v)):
            raise ValueError("invalid printed parameter")


def render_stem(case):
    if any(k not in case for k in ("kind","params","target")):
        raise ValueError("missing visible condition")
    kind, params, target = (case[k] for k in ("kind","params","target"))
    check_params(params)
    if kind not in KINDS or target not in TARGETS:
        raise ValueError("unrecognized topology or target")
    title, context=KINDS[kind]
    target_label,unit=TARGETS[target]
    return (title+"。"+context+QUESTIONS[target]+" 求める量は"+target_label+"。"+
            f"\n回路型: {kind}\n問い: {target} [{unit}]\n条件: "+
            "; ".join(f"{k}={params[k]} [{UNITS[k]}]" for k in sorted(params)))


def _comp(x):
    x=sp.simplify(x)
    if x == 0:
        return "0"
    if x.is_real is not True or x.is_finite is not True:
        raise ValueError("non-real display component")
    z=sp.Abs(x)
    if not (-18 <= Decimal(str(sp.N(z,50))).adjusted() <= 18):
        raise ValueError("display component outside bank range")
    e=Decimal(str(sp.N(z,50))).adjusted()
    if (z < sp.Integer(10)**e) == sp.true:
        e-=1
    elif (z >= sp.Integer(10)**(e+1)) == sp.true:
        e+=1
    step=sp.Integer(10)**(e-5)
    y = z/step
    if y.is_Rational:
        n=round(Fraction(int(y.p), int(y.q)))
    else:
        n=int(Decimal(str(sp.N(y,60))).to_integral_value())
        low, high=(y > n-sp.S.Half),(y < n+sp.S.Half)
        on_edge=sp.Eq(y,n-sp.S.Half) == sp.true or sp.Eq(y,n+sp.S.Half) == sp.true
        if not (low==sp.true and high==sp.true or on_edge and n%2==0):
            raise ValueError("uncertified rounding interval")
    s=format(Decimal(n).scaleb(e-5),"f")
    if "." in s:
        s=s.rstrip("0").rstrip(".")
    return "-" + s if x < 0 and n else s


def choice_text(val):
    re_,im_=sp.expand_complex(sp.sympify(val)).as_real_imag()
    real, imag=_comp(re_),_comp(im_)
    if imag == "0":
        return real
    return real+("" if imag.startswith("-") else "+")+imag+"j"
