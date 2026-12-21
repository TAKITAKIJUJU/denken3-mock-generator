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
            '直流電源（起電力 E・内部抵抗 r）に可変抵抗 RL をつないだとき、負荷 RL で消費される電力の最大値を求める点を確認する。',
            '最大電力供給の条件 RL ＝ r のとき負荷電圧は UL ＝ E ÷ 2 となるため、Pmax ＝ UL² ÷ r（＝ E² ÷ (4r)）で計算する。',
            '電圧の2乗 [V²] ÷ 抵抗 [Ω] ＝ 電力 [W] で単位が直結する。',
            '起電力 E と内部抵抗 r が一定の直流電源に、純抵抗の可変負荷 RL を接続する場合。',
            '①負荷抵抗を内部抵抗の2倍・3倍（RL ＝ 2r, 3r）にした電力と取り違えない（最大は必ず RL ＝ r）。②端子電圧 E/2 をさらに半減して (E/4)²/r にしない。③短絡時（RL ＝ 0）は電流最大でも負荷電圧が 0 V のため負荷電力は 0 W になる。',
            '負荷が小さすぎると負荷電圧が取れず、大きすぎると電流が流れない。RL ＝ r で電源と負荷に電圧を半分ずつ分けるとき、電圧と電流の積（電力）が最大になる。')
        l.rows.extend([
            {'text': '回路全体を流れる電流 I ＝ E ÷ (r ＋ RL) を用い、負荷だけの消費電力 P ＝ I² × RL を式にする。',
             'math': 'P = E² × RL ÷ (r + RL)²'},
            {'text': '分母を 4r×RL ＋ (r − RL)² と変形すると、(r − RL)² ＝ 0 すなわち RL ＝ r のとき電力が最大になる。',
             'math': '(r + RL)² = 4r × RL + (r − RL)²'},
        ])
        for sig, gloss in [('E', '電源の起電力'), ('r', '電源の内部抵抗'), ('RL', '負荷抵抗')]:
            l.symbols.append({'symbol': sig, 'meaning': gloss})
        u = l.line('UL', '最大電力条件（RL＝r）のときの負荷端子電圧', e/2, 'V', step_text='RL ＝ r のとき電源電圧が等分されるため、負荷電圧 UL ＝ E ÷ 2 [V] を求める。')
        # Use the physical maximum condition, not the supplied answer value.
        return l, l.line('P', '負荷で消費する電力の最大値', u.sq()/r, 'W', step_text='負荷電圧 UL [V] の2乗を負荷抵抗（＝内部抵抗 r [Ω]）で割り、最大消費電力 P [W] を求める。'), 1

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
            '中央の検流計抵抗 Rg を合成する前に、対辺の積 R1×R4 ＝ R2×R3 が成り立つ平衡ブリッジかを確認する。',
            '平衡条件 R1×R4 ＝ R2×R3 が成立するため中央の Rg を切り離し、左枝 Ra ＝ R1＋R2 と右枝 Rb ＝ R3＋R4 を並列合成する（R ＝ Ra×Rb÷(Ra＋Rb)）。',
            'すべての抵抗が Ω 単位でそろっているため、直列和と並列合成（積÷和）もそのまま Ω で求まる。',
            '同じ二端子の間に左右2枝を接続し、中央の抵抗 Rg が左右の中点を結ぶ直流ブリッジが平衡している場合。',
            '①平衡時に中央の Rg を全体と並列合成しない（電流 0 のため無視できる）。②左枝のみ（R1＋R2）や右枝のみ（R3＋R4）、あるいは4抵抗の単純直列和を合成抵抗としない。③不平衡ブリッジでは Rg を省けない点に注意する。',
            '左右の分圧比が等しい平衡状態では中央の2つの接続点が同電位になるため、中央の Rg には電流が流れず、左右2枝だけの単純な並列回路として合成できる。')
        left, right = r1*r4, r2*r3
        if left.value != right.value:
            raise ValueError('HOLD:2WAY_NUMERIC_BRIDGE')
        l.rows.append({'text': '対辺の積が等しく平衡条件を満たすことを確認する。中央の Rg には電流が流れないため切り離せる。',
                       'math': f'R1 × R4 = {left.text} = {right.text} = R2 × R3'})
        for i in range(1, 5):
            position = ('左上', '左下', '右上', '右下')[i-1]
            l.symbols.append({'symbol': f'R{i}', 'meaning': f'{position}の抵抗'})
        a = l.line('Ra', '左枝を直列につないだ抵抗', r1+r2, 'Ω', step_text='左枝の直列合成抵抗 Ra ＝ R1 ＋ R2 [Ω] を求める。')
        b = l.line('Rb', '右枝を直列につないだ抵抗', r3+r4, 'Ω', step_text='右枝の直列合成抵抗 Rb ＝ R3 ＋ R4 [Ω] を求める。')
        return l, l.line('R', '二枝を並列につないだ合成抵抗', a*b/(a+b), 'Ω', step_text='左枝 Ra と右枝 Rb を並列合成（積÷和）し、回路全体の合成抵抗 R [Ω] を求める。'), 1

    if k == 'rc_transient_v':
        e, r, c = v
        l = Lesson(
            '無充電の RC 直列回路でスイッチを閉じ、経過時刻 t が時定数 τ ＝ R×C にちょうど等しいときの「コンデンサ端子電圧 VC」が問われている点を確認する。',
            '時定数 τ ＝ R×C [ms] を確認し、t ＝ τ では VC ＝ E×(1 − e⁻¹) ≈ 0.632×E でコンデンサ電圧を求める。',
            'kΩ × µF ＝ 10³ Ω × 10⁻⁶ F ＝ 10⁻³ s ＝ ms なので、時刻 t [ms] と単位をそろえてそのまま比 t÷τ を取れる。',
            '無充電のコンデンサ C に直流電源 E と抵抗 R を直列接続して充電する過渡応答の場合。',
            '①まだ充電されていない残りの割合 e⁻¹ ≈ 0.368 を掛けた値（抵抗側の電圧 E×e⁻¹）と取り違えない（コンデンサ側は 1 − e⁻¹ ≈ 0.632）。②時定数 τ でちょうど半分（0.5E）や 2/3・1/3 と概算しない。③kΩ と µF の積が ms になる単位関係を確認する。',
            'スイッチ直後は大きな充電電流が流れて急速に電圧が上がるが、コンデンサ電圧が E に近づくにつれて上昇は緩やかになり、時定数 τ 経過時点で電源電圧の約 63.2% に達する。')
        tau = l.line('τ', '時定数 R×C', r*c, 'ms', step_text='kΩ × µF ＝ ms の関係から R × C を計算し、時定数 τ [ms] を求める。')
        n = l.line('n', '指定の時刻が時定数の何倍か', T(tau.value)/tau, '', step_text='指定時刻 t [ms] を時定数 τ [ms] で割り、経過倍数 n ＝ t ÷ τ を確認する。')
        l.symbols.append({'symbol': 'e', 'meaning': '自然対数の底（約 2.718）。e⁻¹ ≈ 0.368 は未充電分の割合を表す'})
        left = l.line('D', 'まだ充電されていない電圧の割合 e^(−n)',
                      Term(sp.exp(-n.value), 'e^(−n)'), '', step_text='t ＝ τ（n ＝ 1）における未充電分の割合 D ＝ e^(−n) ≈ 0.368 を求める。')
        charged = l.line('F', 'すでに充電された電圧の割合 1 − e^(−n)', T(1)-left, '', step_text='1 から未充電分 D を引き、コンデンサに充電された割合 F ＝ 1 − D ≈ 0.632 を求める。')
        return l, l.line('VC', '指定時刻のコンデンサ端子電圧', e*charged, 'V', step_text='電源電圧 E [V] に充電割合 F を掛け、指定時刻のコンデンサ端子電圧 VC [V] を求める。'), 1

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
            '磁気結合した2コイルで二次側が開放され、一次電流が一定割合で変化するときの「二次側誘導起電力 E2」を求める点を確認する。',
            '結合係数 k（%÷100）から相互インダクタンス M ＝ k×√(L1×L2) [mH] を求め、一次電流の変化速度 g ＝ ΔI÷Δt [A/ms] を掛けて E2 ＝ M×g [V] を出す。',
            'mH × A/ms ＝ 10⁻³ H × A ÷ (10⁻³ s) ＝ H×A/s ＝ V とミリ同士が相殺し、そのまま V で求まる。',
            '二次側が開放され、一次電流が一定速度で変化するときに二次側誘導起電力の大きさを求める場合。',
            '①結合係数 k を掛け忘れたり（k ＝ 1 と誤認）、M の代わりに片方の自己インダクタンス L2 だけを使わない。②平均電流 ΔI/2 とみなして半分にしない。③mH と ms のミリが打ち消し合うのに二重に 1000 で割って mV にしない。',
            '一次電流が一定の速さで増えるほど二次側を貫く磁束の変化も速くなり、磁気結合の強さを表す相互インダクタンス M ＝ k√(L1L2) に変化速度を掛けると二次起電力 E2 が求まる。')
        q = l.line('k', '小数で表した結合係数', kp/100, '', step_text='結合係数の百分率 [%] を 100 で割り、無次元の小数 k に換算する。')
        m = l.line('M', '二つのコイル間の相互インダクタンス k√(L1L2)', q*(l1*l2).root(), 'mH', step_text='L1 と L2 の積の平方根に結合係数 k を掛け、相互インダクタンス M [mH] を求める。')
        a = l.line('g', '一次電流の1ミリ秒あたりの増加率 ΔI÷Δt', i/ms, 'A/ms', step_text='一次電流の増加量 [A] を変化時間 [ms] で割り、変化速度 g [A/ms] を求める。')
        return l, l.line('E2', '二次側の誘導起電力の大きさ', m*a, 'V', step_text='mH × A/ms ＝ V の関係から相互インダクタンス M に変化速度 g を掛け、誘導起電力 E2 [V] を求める。'), 1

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
