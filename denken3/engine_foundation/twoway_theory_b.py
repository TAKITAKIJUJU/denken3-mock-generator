"""Two-way projections for existing DC, electrostatics and magnetism families.

Operands are exact Terms in the units already printed to the learner. These
paths neither infer inputs from an answer nor change the scored choice key.
The caller validates stem/answer/choices and independently compares the final
Term in canonical units before the structured explanation can be projected.
"""
import sympy as sp

from .practical_working import T, Term


KINDS = frozenset({
    'match_power', 'millman_node_voltage', 'bridge_input_res', 'rc_transient_v',
    'plate_cap_voltage_pull', 'parallel_wires_current',
    'mutual_inductance_emf', 'thevenin_load_current',
})


def plan(k, v, Lesson):
    if k not in KINDS:
        raise ValueError('HOLD:2WAY_FAMILY')
    if any(a.value <= 0 for a in v):
        raise ValueError('HOLD:2WAY_PARAMETERS')
    if k == 'match_power':
        e, r = v
        l = Lesson(
            '負荷だけで消費する電力の最大値を聞いている。',
            '負荷を内部抵抗に合わせると電圧が半分。半分の電圧を二乗し、負荷抵抗で割る。',
            'V の二乗を Ω で割ると W。',
            '起電力と内部抵抗が一定で、変えられるのは純抵抗の負荷だけ。',
            '短絡時は電流が最大でも負荷の電圧はゼロ。電力の最大とは別。',
            '負荷が小さすぎると電圧が取れず、大きすぎると電流が取れない。その釣り合いを探す。')
        l.rows.extend([
            {'text': '回路全体を流れる電流を使い、負荷だけの電力を式にする。',
             'math': 'P = E² × RL ÷ (r + RL)²'},
            {'text': '分母は 4r×RL に二乗の分を足した形になる。二乗の分がゼロになるとき、電力が最も大きい。',
             'math': '(r + RL)² = 4r × RL + (r − RL)²'},
        ])
        for sig, gloss in [('E', '電源の起電力'), ('r', '電源の内部抵抗'), ('RL', '負荷抵抗')]:
            l.symbols.append({'symbol': sig, 'meaning': gloss})
        u = l.line('UL', '二つが同じ抵抗のときの負荷電圧', e/2, 'V')
        # Use the physical maximum condition, not the supplied answer value.
        return l, l.line('P', '負荷で消費する電力の最大値', u.sq()/r, 'W'), 1

    if k == 'millman_node_voltage':
        e1, r1, e2, r2, rl = v
        l = Lesson(
            '二つの電源の正極が同じ接点を向くことを見る。',
            '各起電力を内部抵抗で割って足す。それを負荷も含めた三つの抵抗の逆数の和で割る。',
            'V ÷ Ω は A。Ω の逆数は S で、通しやすさを表す。',
            '並列の二電源は同極性。負荷には別の電源がない。',
            '負荷は電流を消費するので、分母から外してはいけない。',
            '接点に入る向きを正として電流を足す。一方の電源が逆に電流を受け取る場合も式は同じ。')
        l.rows.extend([
            {'text': '共通の端子電圧を VL とおく。電源側では起電力から VL を引いた分が内部抵抗に掛かる。',
             'math': '(E1 − VL) ÷ R1 + (E2 − VL) ÷ R2 = VL ÷ RL'},
            {'text': 'VL を含む項を右へ集める。電源に含まれる項だけが左に残る。',
             'math': 'E1 ÷ R1 + E2 ÷ R2 = VL × (1 ÷ R1 + 1 ÷ R2 + 1 ÷ RL)'},
        ])
        l.symbols.extend({'symbol': s, 'meaning': m} for s,m in [
            ('E1','一つ目の起電力'),('E2','二つ目の起電力'),
            ('R1','一つ目の内部抵抗'),('R2','二つ目の内部抵抗'),('RL','負荷抵抗')])
        j = l.line('I0', '端子電圧を含まない左辺の項の合計', e1/r1+e2/r2, 'A')
        g = l.line('G', '端子電圧に掛かる三つの係数の和', T(1)/r1+T(1)/r2+T(1)/rl, 'S')
        return l, l.line('VL', 'I0 と G の比で求まる負荷電圧', j/g, 'V'), 1

    if k == 'bridge_input_res':
        r1, r2, ratio, _rg = v
        # This family encodes the two *printed* right-hand resistors via a ratio.
        # That storage detail is not a given or a shortcut in the learner view.
        r3, r4 = T((ratio*r1).value), T((ratio*r2).value)
        if any(a.value.is_integer is not True for a in v):
            raise ValueError('HOLD:2WAY_PARAMETERS')
        l = Lesson(
            '中央の抵抗を合成する前に、左右が同じ割合で分圧するかを見る。',
            '対辺の抵抗の積が等しければ、中央を切り離して左右二枝の並列合成だけでよい。',
            'すべて Ω のまま。並列合成は二枝の積を和で割る。',
            '同じ二端子の間に左右の枝を接続し、中央は両枝の抵抗同士の接続点を結ぶ。',
            '左右が平衡していない別の問題では中央の抵抗を省けない。',
            '二つの接続点が同じ高さの電位にあるなら、その間には電流を流す差がない。')
        left, right = r1*r4, r2*r3
        if left.value != right.value:
            raise ValueError('HOLD:2WAY_NUMERIC_BRIDGE')
        l.rows.append({'text': '左右の分圧が一致する条件を確認する。中央両端の電圧差はゼロになる。',
                       'math': f'R1 × R4 = {left.text} = {right.text} = R2 × R3'})
        for i in range(1, 5):
            position = ('左上', '左下', '右上', '右下')[i-1]
            l.symbols.append({'symbol': f'R{i}', 'meaning': f'{position}の抵抗'})
        a = l.line('Ra', '左枝を直列につないだ抵抗', r1+r2, 'Ω')
        b = l.line('Rb', '右枝を直列につないだ抵抗', r3+r4, 'Ω')
        return l, l.line('R', '二枝を並列につないだ合成抵抗', a*b/(a+b), 'Ω'), 1

    if k == 'rc_transient_v':
        e, r, c = v
        l = Lesson(
            '無充電でスイッチを閉じ、時定数ひとつ分だけ待つ点を見る。',
            'コンデンサ側の電圧は、時定数ひとつ分で電源電圧の約 0.632 倍になる。',
            'kΩ × µF は ms。時刻も ms のまま比を取れる。',
            '無充電のコンデンサを直流電源と抵抗に直列接続して充電する場合。',
            '約 0.368 倍は残りの割合で、このときは抵抗側の電圧に当たる。',
            'はじめは勢いよく充電される。電圧が電源に近づくにつれて、増え方はゆるやかになる。')
        tau = l.line('τ', '時定数', r*c, 'ms')
        n = l.line('n', '指定の時刻が時定数の何倍か', T(tau.value)/tau, '')
        l.symbols.append({'symbol': 'e', 'meaning': '残りの割合を表す式に使う定数で、約 2.718'})
        left = l.line('D', 'まだ充電されていない電圧の割合',
                      Term(sp.exp(-n.value), 'e^(−n)'), '')
        charged = l.line('F', 'すでに充電された電圧の割合', T(1)-left, '')
        return l, l.line('VC', '指定時刻のコンデンサ端子電圧', e*charged, 'V'), 1

    if k == 'plate_cap_voltage_pull':
        v0, d1, d2, er = v
        if d2.value <= d1.value:
            raise ValueError('HOLD:2WAY_PARAMETERS')
        l = Lesson(
            '電源を外したまま極板を動かす。一定なのは電圧ではなく電荷。',
            '初期電圧に間隔の比を掛け、入れた誘電体の比誘電率で割る。',
            '間隔は両方 mm のまま比を取る。比誘電率に単位はない。',
            '同じ極板で、電荷の漏れ・端の影響がなく、極板間を一様な材料で満たす。',
            '極板間隔を広げると容量は小さくなるが、誘電体を入れると逆に大きくなる。',
            '電荷を同じ数だけ載せるなら、蓄えやすい状態ほど電圧は低くてすむ。')
        l.rows.extend([
            {'text': '極板の面積が同じなので、容量は比誘電率を間隔で割った値に比例する。',
             'math': 'C2 ÷ C1 = εr × (d1 ÷ d2)'},
            {'text': '電源との接続がなく、漏れも無視する。容量と電圧を掛けた電荷は変わらない。',
             'math': 'C1 × V1 = C2 × V2'},
        ])
        l.symbols.extend({'symbol': s, 'meaning': m} for s,m in [
            ('C1','変更前の容量'),('C2','変更後の容量'),('V1','充電直後の電圧'),
            ('εr','入れた材料の比誘電率'),('d1','変更前の極板間隔'),('d2','変更後の極板間隔')])
        ratio = l.line('kC', '変更後の容量が初期容量の何倍か', er*d1/d2, '')
        return l, l.line('V2', '一定の電荷を保ったときの端子電圧', v0/ratio, 'V'), 1

    if k == 'parallel_wires_current':
        r, f = v
        l = Lesson(
            '二本は同じ向きに同じ電流を流し、力は単位長さあたりで与えられている。',
            '力と導体間隔を掛け、問題の単位なら 0.02 で割って平方根を取る。',
            '距離を cm、力を mN/m のまま使うと係数は 0.02。',
            '真空中で十分長い平行直線導体を二本使い、同じ大きさの電流を流す。',
            '電流が二本とも効くので、最後に平方根が必要。長さはもう一度掛けない。',
            '片方の電流が作る磁界が、相手の電流を引く。どちらの電流も力の大きさに効く。')
        l.rows.extend([
            {'text': '真空の透磁率を 2π で割り、平行導体の力の式に入る係数を出す。',
             'math': 'a = (4π×10⁻⁷) ÷ (2π) = 2×10⁻⁷'},
            {'text': '片方の磁界は距離に反比例する。そこにもう片方の電流を掛けると、同じ電流が二回掛かる。',
             'math': 'Fsi = 2×10⁻⁷ × I² ÷ rsi'},
            {'text': '力を N/m から mN/m に、間隔を m から cm の数値に書き換える。係数には 1000 と 100 が掛かる。',
             'math': 'F = (2×10⁻⁷ × 1000 × 100) × I² ÷ r = 0.02 × I² ÷ r'},
        ])
        l.symbols.extend({'symbol': s, 'meaning': m} for s,m in [
            ('a','力の式の係数'),
            ('Fsi','単位長さあたりの力を N/m で表した数値'),('rsi','導体の間隔を m で表した数値'),
            ('F','単位長さあたりの力を mN/m で表した数値'),('r','導体の間隔を cm で表した数値')])
        z = l.line('I²', '電流を二乗した値', f*r/T('0.02'), 'A²')
        return l, l.line('I', '同じ向きに流れる片方の電流', z.root(), 'A'), 1

    if k == 'mutual_inductance_emf':
        l1, l2, kp, i, ms = v
        if kp.value > 100:
            raise ValueError('HOLD:2WAY_PARAMETERS')
        l = Lesson(
            '一次電流は一定の速さで変わり、二次は開放されている。',
            '二つの自己インダクタンスの積の平方根に結合係数を掛け、一次電流の増加を時間で割った値を掛ける。',
            'mH × A/ms は V。係数の百分率だけ小数に直す。',
            '一次の電流の変わり方が一定で、求めるのは二次端子の起電力の大きさ。',
            '電流の平均値ではなく、電流の増加量を使う。',
            '一次電流が速く増えるほど、二次側を通る磁束の変わり方も速くなる。')
        q = l.line('k', '小数で表した結合係数', kp/100, '')
        m = l.line('M', '二つのコイル間の相互インダクタンス', q*(l1*l2).root(), 'mH')
        a = l.line('g', '一次電流の一ミリ秒あたりの増加', i/ms, 'A/ms')
        return l, l.line('E2', '二次側の誘導起電力の大きさ', m*a, 'V'), 1

    # thevenin_load_current
    e, r1, r2, r3, pl = v
    l = Lesson(
        '電源側から負荷を見るのではなく、R2 の両端を境に回路を分ける。',
        '電源側を、無負荷の分圧電圧と R1・R2 の並列抵抗に置き換え、R3 と負荷を直列に戻す。',
        'V ÷ Ω は A。抵抗は全て Ω のまま足せる。',
        '理想電圧源と抵抗だけの回路で、R3 は負荷と直列にある。',
        '等価抵抗を求めるときだけ理想電源を短絡する。無負荷電圧を出すときは電源を残す。',
        '負荷から見ると電源側の複雑な部分も、一つの電池とその内部の抵抗に置き換えられる。')
    u = l.line('Vth', '負荷側を外したときに R2 に掛かる分圧電圧', e*r2/(r1+r2), 'V')
    r = l.line('Rth', '電源を短絡したときの R1 と R2 の並列抵抗', r1*r2/(r1+r2), 'Ω')
    z = l.line('Rsum', '負荷を戻して電流が通る全体の抵抗', r+r3+pl, 'Ω')
    return l, l.line('IL', '負荷抵抗に流れる電流', u/z, 'A'), 1
