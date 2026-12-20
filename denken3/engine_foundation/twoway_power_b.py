"""Two distinct learning routes for verified power calculation cards.

Use the practical units of the printed input; scale only the final exact
Term back to the invariant internal units. This layer neither admits new
problem data nor changes keys, rounding, or the independent solver.
"""
from .practical_working import T

KINDS = frozenset((
    'dist_bal', 'feeder_pair', 'dist_current', 'sub_eff_max',
    'line_drop_pf', 'short_circuit_mva',
))
_COUNTS = {'dist_bal': 2, 'feeder_pair': 3, 'dist_current': 3,
           'sub_eff_max': 4, 'line_drop_pf': 5, 'short_circuit_mva': 5}


def _require(condition):
    if not condition:
        raise ValueError('HOLD:2WAY_POWER_CONDITIONS')


def plan(k, i, v, Lesson):
    if k not in KINDS:
        raise ValueError('HOLD:2WAY_FAMILY')
    _require(type(i) is int and i in ((0, 1) if k == 'feeder_pair' else (0,)))
    _require(len(v) == _COUNTS[k] and all(t.value.is_positive is True for t in v))
    a, b = v[:2]
    rt3 = T(3).root()
    if k == 'dist_bal':
        lesson = Lesson(
            '中性線を聞かれたら、両側の負荷電流の向きを見る。',
            'この配線と負荷なら、大きい側の電流から小さい側の電流を引くだけ。',
            '二つの値はどちらも A の実効値。そのまま差を取れる。',
            '理想中性線をもつ単相三線式で、両外線の負荷が抵抗のみの場合。',
            '二つの値を足さない。両側に同じ電流が流れるなら中性線では打ち消される。',
            '各負荷の電圧は中性線を基準にすると逆向き。片側をプラスに決めて合流で足し、最後に符号を外す。',
        )
        diff = lesson.line('D', '一つ目の向きを正とした中性線の電流', a-b, 'A')
        return lesson, lesson.line('IN', '求める中性線電流の大きさ', diff.absolute(), 'A'), 1

    c = v[2]
    if k == 'dist_current':
        _require(b.value <= 1)
        lesson = Lesson(
            '三相負荷の有効電力 P [kW]・遅れ力率 cosφ・線間電圧 V [V] から、配電線1本の線電流 I [A] を逆算する問題であることを確認する。',
            '線間電圧 V [V] を 1000 で割って VkV [kV] に換算し、皮相電力 S ＝ P ÷ cosφ [kVA] を √3 × VkV で割って I ＝ P ÷ (√3 × VkV × cosφ) [A] を求める。',
            '1 kV ＝ 1000 V で線間電圧を kV に直せば、kW ÷ kV ＝ kVA ÷ kV ＝ A となり 1000 の桁ズレを防げる。',
            '対称三相3線式で負荷が平衡し、電圧・電流が正弦波実効値である場合。',
            '①√3 を掛け忘れて単相式 P/(V cosφ) にしたり、逆に √3 で二重に割らない。'
            '②力率 cosφ を無視したり、割るべきところを掛けて P×cosφ/(√3 V) にしない（皮相電力 S ＝ P÷cosφ は有効電力以上になる）。'
            '③kW と V をそのまま割って 1000 倍ずれる単位ミスに注意する。',
            '三相有効電力の式 P [kW] ＝ √3 × VkV [kV] × I [A] × cosφ を I について解く。まず P を力率 cosφ で割って皮相電力 S [kVA] に戻し、次に √3 × VkV で割ると線電流 I [A] が求まる。',
        )
        vkv = lesson.line('VkV', 'kVに換算した線間電圧', c/T(1000), 'kV', step_text='1 kV ＝ 1000 V の単位換算として、線間電圧 [V] を 1000 で割り VkV [kV] にそろえる。')
        s_kva = lesson.line('S', '三相負荷の皮相電力 P÷cosφ', a/b, 'kVA', step_text='有効電力 [kW] を力率 cosφ で割り、三相皮相電力 S [kVA] を求める。')
        v3 = lesson.line('Veq', '三相換算電圧係数 √3×VkV', rt3*vkv, 'kV', step_text='線間電圧 VkV [kV] に三相の係数 √3 を掛けた分母 Veq [kV] を求める。')
        return lesson, lesson.line('I', '配電線1本を流れる線電流の実効値', s_kva/v3, 'A', step_text='kVA ÷ kV ＝ A の関係から皮相電力 S を Veq で割り、線電流の実効値 I [A] を求める。'), 1

    if k == 'feeder_pair':
        _require(a.value**2 > 4*b.value*c.value)
        lesson = Lesson(
            '受電端が送電端の半分を超えるという指定に注目する。' if not i
            else '受電端の電圧は、小問 (a) の丸め前の値を使う。',
            '送電端電圧を Vs、抵抗を R、負荷電力を P として、(Vs ＋ √(Vs² − 4RP)) ÷ 2 を選ぶ。'
            if not i else '線路損失は受電電力に (送電端電圧 ÷ 受電端電圧 − 1) を掛けても求まる。',
            'Ω × MW は kV²。電圧は最初から kV のままでよい。'
            if not i else 'MW ÷ kV は kA。kA² × Ω なら MW。',
            '平衡三相で抵抗だけの線路、力率 1 の定電力負荷。問題が指定する高電圧側で運転する。',
            '電流は受電電圧で決まるので、送電端電圧から固定電流とみなさない。'
            if not i else '一相の発熱だけを答えない。途中の近似表示を次の式へ代入し直さない。',
            '受電端電圧と降下の和は送電端電圧。電流を消去すると、二つの積は抵抗×負荷電力になる。二つの平均を出し、平均の二乗から積を引けば、どちらも平均からどれだけ離れているか分かる。'
            if not i else '前半で選んだ高い側の電圧を式のまま使う。三本の電線に同じ電流が流れるので、一本ずつ熱に変わる分を合わせれば失われる総電力になる。',
        )
        # Vs−Vr=√3 R I and P=√3 Vr I imply (Vs−Vr)Vr=RP.
        # Both voltages use kV, P uses MW. Completing the square gives
        # (Vr−Vs/2)²=(Vs/2)²−RP; only the positive offset is admitted.
        half = lesson.line('Vh', '送電端の半分の電圧', a/2, 'kV')
        product = lesson.line('M', '受電電圧と線間電圧降下の積', b*c, 'kV²')
        d2 = lesson.line('D', '受電電圧が半分の点から離れる量の二乗', half.sq()-product, 'kV²')
        d = lesson.line('dV', '半分の点から離れる電圧の大きさ', d2.root(), 'kV')
        if not i:
            lesson.line('Vl', '半分より低い側の候補', half-d, 'kV')
        vr = lesson.line('Vr', '条件を満たす半分より高い受電端電圧', half+d, 'kV')
        if not i:
            return lesson, vr, 1000
        current = lesson.line('I', '受電電力を供給する一線の電流', c/(rt3*vr), 'kA')
        loss = lesson.line('P1', '一本の線で熱になる電力', current.sq()*b, 'MW')
        return lesson, lesson.line('Pl', '三線で失われる合計の電力', T(3)*loss, 'MW'), 10**6

    d = v[3]
    if k == 'sub_eff_max':
        _require(b.value <= c.value and d.value < 1)
        lesson = Lesson(
            '効率最大と聞かれたら、無負荷損と実際の負荷損が等しくなる点を探す。',
            '無負荷損を定格負荷損で割って平方根を取り、その負荷率の出力を「出力＋無負荷損の二倍」で割る。',
            'kVA に力率を掛けると kW。損失も kW のまま足せる。',
            '二次電圧と力率が一定で、無負荷損は一定、負荷損は電流の二乗に比例する。求めた負荷率が定格以下の場合。',
            '効率は出力を入力で割る。ここでは百分率にしない。',
            '出力あたりの無負荷損は負荷を増やすほど下がり、出力あたりの負荷損は逆に増える。二つの積は一定なので、二つが同じときに合計が最も小さい。',
        )
        r = lesson.line('r', '二種類の損失が等しくなる負荷率', (b/c).root(), '')
        pout = lesson.line('Po', 'その負荷率で二次側に出る有効電力', r*a*d, 'kW')
        pcu = lesson.line('Pc', 'その負荷率で発生する負荷損', c*r.sq(), 'kW')
        pin = lesson.line('Pin', '出力と二種類の損失を合わせた入力', pout+pcu+b, 'kW')
        return lesson, lesson.line('η', '出力が入力に占める割合', pout/pin, ''), 1

    e = v[4]
    if k == 'line_drop_pf':
        _require(e.value < 1)
        lesson = Lesson(
            '遅れ力率 cosφ の平衡三相送電線で、問題文指定の近似式 ΔV ＝ √3 I (R cosφ ＋ X sinφ) をそのまま適用する問題であることを確認する。',
            'sinφ ＝ √(1 − cos²φ) と線電流 I ＝ P ÷ (√3 × Vr × cosφ) [kA] を求め、1相降下 dV1 ＝ I × (R cosφ ＋ X sinφ) [kV] を √3 倍して線間電圧降下 ΔV [kV] を出す。',
            'P [MW] ÷ (√3 × Vr [kV] × cosφ) は 10⁶ ÷ 10³ ＝ 10³ A ＝ kA となり、さらに kA × Ω ＝ kV（1 kV 未満は ×1000 で V 表示）で単位が直結する。',
            '平衡三相3線式で並列アドミタンスを無視し、遅れ力率負荷に対する線間電圧降下の標準近似式を用いる場合。',
            '①最後の √3 倍を忘れて1相分の電圧降下 dV1 をそのまま答えない。②単相2線式の係数 2 を使わない。'
            '③cosφ と sinφ を入れ替えたり、線電流 I の分母から cosφ を落とさない。④遅れ力率では R cosφ と X sinφ は加算であり、差し引いたり X sinφ を無視しない。',
            'まず受電電力 P [MW] と線間電圧 Vr [kV]・力率 cosφ から線電流 I [kA] を出し、1相あたりの有効インピーダンス成分 Zeff ＝ R cosφ ＋ X sinφ [Ω] を掛けてから √3 倍で線間電圧降下 ΔV [kV] に戻す。',
        )
        sin = lesson.line('sinφ', '力率 cosφ から求めた正弦値 √(1−cos²φ)', (T(1)-e.sq()).root(), '', step_text='sin²φ ＋ cos²φ ＝ 1 より、遅れ力率角の正弦 sinφ ＝ √(1 − cos²φ) を求める。')
        cur = lesson.line('I', 'kA単位の送電線電流 P÷(√3×Vr×cosφ)', d/(rt3*c*e), 'kA', step_text='MW ÷ kV ＝ kA の単位関係を使い、P ÷ (√3 × Vr × cosφ) から線電流 I [kA] を求める。')
        zeff = lesson.line('Zeff', '力率角を反映した1相分の降下インピーダンス Rcosφ＋Xsinφ', a*e+b*sin, 'Ω', step_text='遅れ力率の近似式に従い、R × cosφ ＋ X × sinφ で1相分の降下係数 Zeff [Ω] を求める。')
        phase = lesson.line('dV1', '1相あたりの電圧降下', cur*zeff, 'kV', step_text='kA × Ω ＝ kV の関係から I × Zeff を計算し、1相あたりの電圧降下 dV1 [kV] を求める。')
        return lesson, lesson.line('ΔV', '三相線間電圧降下の近似値', rt3*phase, 'kV', step_text='1相分の降下 dV1 [kV] を √3 倍し、線間電圧降下 ΔV [kV]（1 kV 未満は V 表示）を求める。'), 1000

    # Short-circuit method B uses physical impedances and shows the exact unit
    # bridge (kV)² / MVA = Ω and kV / Ω = kA alongside %Z rebasing traps.
    lesson = Lesson(
        '変圧器の %リアクタンスが「自己容量基準」、送電線の %リアクタンスが「系統基準容量」と基準容量が異なっている点を確認する。',
        '基準容量 Sbase [MVA] へそろえた合計 %Z ＝ %Zt×(Sbase÷St) ＋ %Zl を 100 で割って小数にし、基準電流 In ＝ Sbase÷(√3×Vn) [kA] をその小数で割る（オーム法でも完全に一致）。',
        '(kV)² ÷ MVA ＝ 10⁶ ÷ 10⁶ ＝ Ω で実リアクタンス [Ω] が出る。また MVA ÷ (√3 × kV) ＝ kA、kV ÷ Ω ＝ kA で短絡電流が直接 kA になる。',
        '線路側の共通基準線間電圧 Vn のもとで故障前電圧を Vn とし、抵抗と並列容量を無視した三相完全短絡の場合。',
        '①基準容量換算を忘れて %Zt と %Zl をそのまま足したり、容量比を逆に St÷Sbase と掛けない（必ず Sbase÷St を掛ける）。'
        '②三相の √3 を落として単相計算にしない。③% の数値を 100 で割らずに使ったり、分子に自己容量 St を使ったり、送電線 %Zl を足し忘れない。',
        '基準容量が異なる %リアクタンスはそのまま足せないため、各機器を共通の基準線間電圧 Vn における実リアクタンス [Ω]（または共通基準容量の p.u. 値）へ換算してから直列加算し、1相分の相電圧 Vp ＝ Vn/√3 を割って対称短絡電流 Isc [kA] を出す。',
    )
    zt = lesson.line('Zt', '変圧器自己容量基準の基準インピーダンス Vn²÷St', b.sq()/c, 'Ω', step_text='(kV)² ÷ MVA ＝ Ω の単位換算を使い、変圧器自己容量での基準インピーダンス Zt [Ω] を求める。')
    zl = lesson.line('Zl', '系統基準容量での基準インピーダンス Vn²÷Sbase', b.sq()/a, 'Ω', step_text='同じく Vn² ÷ Sbase を計算し、系統基準容量での基準インピーダンス Zl [Ω] を求める。')
    xt = lesson.line('Xt', 'Ωに換算した変圧器のリアクタンス', zt*d/T(100), 'Ω', step_text='変圧器の百分率リアクタンス [%] を 100 で割って Zt に掛け、実リアクタンス Xt [Ω] を求める。')
    xl = lesson.line('Xl', 'Ωに換算した送電線のリアクタンス', zl*e/T(100), 'Ω', step_text='送電線の百分率リアクタンス [%] を 100 で割って Zl に掛け、実リアクタンス Xl [Ω] を求める。')
    x = lesson.line('X', '短絡点から見た直列合計リアクタンス', xt+xl, 'Ω', step_text='同じ Ω 単位にそろえた Xt と Xl を直列加算し、合計リアクタンス X [Ω] を求める。')
    vp = lesson.line('Vp', '故障前の基準線間電圧に対応する相電圧 Vn÷√3', b/rt3, 'kV', step_text='基準線間電圧 [kV] を √3 で割り、1相分の等価電源電圧 Vp [kV] を求める。')
    return lesson, lesson.line('Isc', '三相完全短絡時の対称短絡電流実効値', vp/x, 'kA', step_text='kV ÷ Ω ＝ kA の関係から相電圧 Vp [kV] を合計リアクタンス X [Ω] で割り、短絡電流 Isc [kA] を求める。'), 1000
