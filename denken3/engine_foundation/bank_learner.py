"""Exam prose for the isolated theory bank. All solver inputs are visible.

The inverse grammar recognizes just these ideal models, not arbitrary exam
Japanese. It fails closed on changed/ambiguous wording instead of recovering
missing conditions from audit metadata. No key, solution or seed enters it.
"""
from __future__ import annotations

from functools import lru_cache
import re
from string import Formatter

from .bank_display import UNITS, check_params
from .bank_engineering import format_given, parse_given

SYMBOLS = dict(vin="Vin", rin="Rin", rf="Rf", rail="Vs", vcc="VCC",
               vbe="VBE", rb="RB", rc="RC", re="RE", r1="R1", r2="R2",
               beta="β", vs="VS", vz="VZ", rs="RS", rl="RL", pmax="Pmax",
               r_ohm="R", l_h="L", c_f="C", v_rms="Vrms", omega_rad_s="ω")

# {field} denotes the exact displayed quantity including its unit; symbols and
# human prose are not taken from the input. Each topology describes its nodes
# sufficiently for a solver without the illustration.
_PARTS = {
    "opamp_inv": (
        "図の反転増幅回路では、理想オペアンプの＋入力を接地した。"
        "入力抵抗 Rin＝{rin}、帰還抵抗 Rf＝{rf} とし、Vin＝{vin} を加える。"
        "電源は ±{rail} とし、出力は飽和していない。",
        ("gain", "vout", "iin")),
    "opamp_noninv": (
        "図の非反転増幅回路の＋入力に Vin＝{vin} を加える。"
        "－入力から接地までの抵抗は Rin＝{rin}、出力までの帰還抵抗は Rf＝{rf} である。"
        "オペアンプは理想的で、電源 ±{rail} の範囲内で動作する。",
        ("gain", "vout", "iin")),
    "npn_fixed": (
        "図のエミッタ接地回路では、VCC＝{vcc} からベースに RB＝{rb}、"
        "コレクタに RC＝{rc} を接続した。NPNトランジスタは能動領域で動作し、"
        "VBE＝{vbe}、直流電流増幅率 β＝{beta} とする。",
        ("ib", "ic", "vce")),
    "npn_divider": (
        "図のNPN分圧バイアス回路で、電源 VCC＝{vcc}、ベース分圧抵抗は電源側 R1＝{r1}、"
        "接地側 R2＝{r2} である。RC＝{rc}、RE＝{re} とし、能動領域での VBE＝{vbe}、"
        "β＝{beta} とする。ベース電流は無視しない。",
        ("ib", "ic", "vce")),
    "zener": (
        "図の定電圧回路で、VS＝{vs} から RS＝{rs} を介して負荷 RL＝{rl} に給電する。"
        "負荷と並列のツェナーダイオードは逆方向で動作し、ツェナー電圧 VZ＝{vz}、"
        "許容電力 Pmax＝{pmax} とする。",
        ("iz", "il", "is", "pz")),
    "parallel_rlc": (
        "抵抗 R＝{r_ohm}、コイル L＝{l_h}、コンデンサ C＝{c_f} を図のように並列に接続し、"
        "実効値 Vrms＝{v_rms}、角周波数 ω＝{omega_rad_s} の正弦波電圧を加える。"
        "コイルとコンデンサの損失は無視する。",
        ("z_ohm", "i_rms_a", "p_w", "q_var", "pf")),
    "series_rl_parallel_c": (
        "図の回路では、抵抗 R＝{r_ohm} とコイル L＝{l_h} の直列枝に、"
        "コンデンサ C＝{c_f} を並列に接続した。電源は正弦波で、実効値 Vrms＝{v_rms}、"
        "角周波数 ω＝{omega_rad_s} である。抵抗以外の損失は無視する。",
        ("z_ohm", "i_rms_a", "p_w", "q_var", "pf")),
    "series_rc_parallel_l": (
        "抵抗 R＝{r_ohm} とコンデンサ C＝{c_f} の直列枝に、コイル L＝{l_h} を並列に接続する。"
        "両端に実効値 Vrms＝{v_rms}、角周波数 ω＝{omega_rad_s} の正弦波電圧を加える。"
        "コイルとコンデンサは理想素子とする。",
        ("z_ohm", "i_rms_a", "p_w", "q_var", "pf")),
    "parallel_resonance": (
        "図の並列回路では R＝{r_ohm}、L＝{l_h}、C＝{c_f} である。"
        "正弦波電源の実効値 Vrms＝{v_rms} を一定に保ち、周波数を変えて共振させる。"
        "コイルとコンデンサの損失は無視する。",
        ("f0_hz", "z_ohm", "i_rms_a")),
}

_ASK = {
    "gain": "電圧利得 Vout/Vin の値はどれか。",
    "vout": "接地を基準とした出力電圧 Vout はいくらか。",
    "iin": "入力電圧源から増幅回路へ流れる向きを正とすると、入力電流 Iin はいくらか。",
    "ib": "ベースに流れ込む直流電流 IB はいくらか。",
    "ic": "コレクタに流れる直流電流 IC はいくらか。",
    "vce": "エミッタを基準としたコレクタの電圧 VCE はいくらか。",
    "iz": "ツェナーダイオードを逆方向に流れる電流 IZ はいくらか。",
    "il": "負荷抵抗 RL に流れる電流 IL はいくらか。",
    "is": "電源がこの回路に供給する電流 IS はいくらか。",
    "pz": "ツェナーダイオードが消費する電力 PZ はいくらか。",
    "z_ohm": "誘導性リアクタンスを ＋jX と表すとき、電源端子から見た合成インピーダンス Z はどれか。",
    "i_rms_a": "電源から回路に流れる電流の実効値 Irms はいくらか。",
    "p_w": "回路全体が消費する有効電力 P はいくらか。",
    "q_var": "遅れを正、進みを負としたとき、回路全体が吸収する無効電力 Q はいくらか。",
    "pf": "電源から見た回路全体の力率 cos φ の大きさはどれか。",
    "f0_hz": "共振周波数 f0 はいくらか。",
}
_RES_ASK = {"z_ohm": "共振したとき、電源端子から見た合成インピーダンス Z はいくらか。",
            "i_rms_a": "共振したとき、電源電流の実効値 Irms はいくらか。"}


def _ask(kind, target):
    if target not in _PARTS[kind][1]:
        raise ValueError("HOLD: unsupported requested measurement")
    return _RES_ASK.get(target, _ASK[target]) if kind == "parallel_resonance" else _ASK[target]


@lru_cache(maxsize=len(_PARTS))
def _grammar(kind):
    parts, fields = [], []
    for literal, key, _, _ in Formatter().parse(_PARTS[kind][0]):
        parts.append(re.escape(literal))
        if key:
            fields.append(key)
            # No user regex, expression parser, free text or unbounded match.
            parts.append(rf"(?P<{key}>[0-9A-Za-zµμΩ./ -]{{1,80}})")
    return tuple(fields), re.compile("".join(parts))


def render_learner(case):
    """Serialize only the learner's problem. Givens remain exact, not rounded."""
    if not isinstance(case, dict):
        raise ValueError("HOLD: no typed case")
    kind, params, target = (case.get(k) for k in ("kind", "params", "target"))
    if not isinstance(kind, str) or kind not in _PARTS or not isinstance(target, str):
        raise ValueError("HOLD: unknown topology or target")
    check_params(params)
    keys, _ = _grammar(kind)
    if set(params) != set(keys):
        raise ValueError("HOLD: incomplete or unexpected visible condition")
    quantities = {k: format_given(params[k], UNITS[k]) for k in keys}
    return _PARTS[kind][0].format_map(quantities) + "\n" + _ask(kind, target)


def read_learner(stem):
    """Decode only the rendered words and units. Missing conditions are never inferred."""
    if not isinstance(stem, str) or not 1 <= len(stem) <= 1200 or stem.count("\n") != 1:
        raise ValueError("HOLD: malformed learner question")
    body, question = stem.split("\n")
    for kind, (_, targets) in _PARTS.items():
        match = _grammar(kind)[1].fullmatch(body)
        if not match:
            continue
        target = next((t for t in targets if _ask(kind, t) == question), None)
        if target is None:
            raise ValueError("HOLD: missing or unsupported visible request")
        params = {}
        for field, printed in match.groupdict().items():
            q = parse_given(printed, UNITS[field])
            if field != "vin" and q <= 0:
                raise ValueError("HOLD: invalid printed component or supply")
            params[field] = str(q)
        check_params(params)
        return {"kind": kind, "params": params, "target": target}
    raise ValueError("HOLD: missing or unrecognized displayed circuit conditions")
