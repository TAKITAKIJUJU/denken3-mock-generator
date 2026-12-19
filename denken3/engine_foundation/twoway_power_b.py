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
            '有効電力と線間電圧が分かっている。電流をそのまま逆算できる。',
            '三相合計の電力を、√3・線間電圧・力率を掛けた値で割る。',
            'kW ÷ kV は A。与えられた V を先に kV に直すと扱いやすい。',
            '三つの相が等しく、電圧と電流は正弦波の実効値。',
            '力率を掛け直すのではなく、力率でも割る。',
            '一相ずつ見ると、同じ向きの電流成分だけが電力を運ぶ。力率はその成分が全体に占める割合。',
        )
        p = lesson.line('P1', '負荷の一相あたりの有効電力', a/3, 'kW')
        vp = lesson.line('V1', '等価な星形で各相に掛かる電圧', c/(T(1000)*rt3), 'kV')
        ip = lesson.line('Ip', '相電圧と同じ向きの電流成分', p/vp, 'A')
        return lesson, lesson.line('I', '一線に流れる全電流の実効値', ip/b, 'A'), 1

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
            '「遅れ力率」と、指定された近似式に注目する。',
            '有効電力を受電端電圧で割り、R ＋ X tanφ を掛ける。tanφ は √(1 − 力率²) ÷ 力率。',
            'MW ÷ kV は kA。kA × Ω は kV。',
            '平衡三相で両電圧は線間実効値。並列成分は無視し、受電電圧と同じ向きの降下だけを近似に使う。',
            '電圧を下げる向きに投影する。遅れ負荷なら抵抗分とリアクタンス分がともに足される。',
            '電流には受電電圧と同じ向きの成分と四分の一周期遅れる成分がある。コイルの電圧は電流より四分の一周期進むため、遅れ電流が受電電圧と同じ向きの降下を作る。',
        )
        p = lesson.line('Ip', '有効電力を運ぶ線電流の成分', d/(rt3*c), 'kA')
        sin = lesson.line('sinφ', '力率の角度で直角方向になる割合', (T(1)-e.sq()).root(), '')
        q = lesson.line('Iq', '四分の一周期遅れる線電流成分の大きさ', p*sin/e, 'kA')
        phase = lesson.line('dV1', '一相で受電電圧と同じ向きになる降下', a*p+b*q, 'kV')
        return lesson, lesson.line('ΔV', '三相線間電圧の降下の近似値', rt3*phase, 'kV'), 1000

    # Short-circuit method B uses physical impedances instead of carrying a
    # percentage from two inconsistent bases into the same series sum.
    lesson = Lesson(
        '二つのリアクタンスの百分率は基準容量が違う。',
        '変圧器の百分率に「系統の基準容量 ÷ 自己容量」を掛け、線路分を足す。基準線電流をその合計の小数で割る。',
        'MVA ÷ kV は kA。基準線電流の計算ではさらに √3 で割る。',
        '共通の線路側基準電圧、故障前の電圧は基準値。理想電源、抵抗なしの三相完全短絡。',
        '容量の比を逆にしない。% のまま基準電流を割らない。',
        '両機器を線路側の Ω へ直せば、容量の異なる物差しを一緒に足す必要がない。三相は対称なので、一相の電圧で一相の短絡電流が出せる。',
    )
    zt = lesson.line('Zt', '変圧器の自己容量を用いた基準インピーダンス', b.sq()/c, 'Ω')
    zl = lesson.line('Zl', '系統の基準容量を用いた基準インピーダンス', b.sq()/a, 'Ω')
    xt = lesson.line('Xt', '線路側から見た変圧器のリアクタンス', zt*d/100, 'Ω')
    xl = lesson.line('Xl', '送電線のリアクタンス', zl*e/100, 'Ω')
    x = lesson.line('X', '短絡地点から見た直列リアクタンスの合計', xt+xl, 'Ω')
    vp = lesson.line('Vp', '短絡前の基準線間電圧から換算した相電圧', b/rt3, 'kV')
    return lesson, lesson.line('Isc', '三相完全短絡時に一線を流れる対称短絡電流', vp/x, 'kA'), 1000
