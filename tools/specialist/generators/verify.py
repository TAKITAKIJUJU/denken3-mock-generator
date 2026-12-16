"""Independent decimal checks by back-substitution and phase projection."""
import re
from decimal import Decimal as D, localcontext, ROUND_HALF_UP

class Hold(ValueError):pass

def certify(q):
    with localcontext() as ctx:
        ctx.prec=60
        k=q['kind']
        d=list(map(lambda n:D(str(n)),q['givens']))
        numbers=[D(x) for x in re.findall(r'(?<![0-9])([0-9]+(?:[.][0-9]+)?) (?=m|kW|kVA|%|Ω|A)',q['stem'])]
        if k in ('flow','hydro'):numbers.remove(D('9.8'))
        if k=="current":numbers.reverse()
        if numbers!=d:raise Hold()
        if k in ('flow','hydro'):
            h,t,g,x=d
            # Reverse the generator and turbine losses.
            def required(kw):return kw*1000/(g/100)/(t/100)/(D('9.8')*h*1000)
            y=required(x) if k=='flow' else x/required(1)
        elif k in ('drop','loss'):
            i,p,r,x=d
            real=i*p/100
            imag=(i*i-real*real).sqrt()
            y=((real*r+imag*x)*D(3).sqrt() if k=='drop' else
               3*(real*(real*r+imag*x)+imag*(imag*r-real*x))/1000)
        elif k=='wind':
            diameter,v,cp,e=d
            mass=D('0.3')*D('3.14159265358979323846264338327950288')*diameter**2*v
            y=mass*v**2*cp*e/20000000
        elif k=='current':
            w,r=d
            y=(w*1000/r/3).sqrt()
        elif k=='iron':
            s,l,p,e,c=d
            y=(s*p*l*(100-e)/e-c*l*l)/10000
        elif k=='efficiency':
            s,l,p,f,c=d
            total=s*p*l/10000+f+c*l*l/10000
            y=100*(1-(f+c*l*l/10000)/total)
        elif k=='parallel':
            s,t,a,b,w=d
            y=w*b*s/(a*t+b*s)
            if y>s or w-y>t:raise Hold()
        else:raise Hold()
        unit=dict(wind='kW',iron='kW',current='A',flow='m³/s',hydro='kW',drop='V',loss='kW',efficiency='%',parallel='kVA')[k]
        if any(not x.endswith(' '+unit) for x in q['choices']):raise Hold()
        vals=[D(x.split()[0]) for x in q['choices']]
        from .quality import order
        order(vals)
        rounded=y.quantize(D('.01'),rounding=ROUND_HALF_UP)
        if (len(vals)!=5 or len(set(vals))!=5 or min(vals)<=0 or
            any(v.as_tuple().exponent!=-2 for v in vals) or abs(y-rounded)>=D('.0049999999')
            or rounded not in vals or vals.index(rounded)+1!=q['answer'] or
            any(abs(x-z)<D('.03') for x,z in zip(sorted(vals),sorted(vals)[1:]))):raise Hold()
        return rounded

def power(f,d):
    with localcontext() as c:
        c.prec=48
        a=list(map(lambda v:D(str(v)),d))
        if f=='hydro':
            h,q,t,g,hours=a
            energy=9800*h*q*hours*(t/100)*(g/100)/1000000
            return [(energy*1000/hours,'kW'),(energy,'MWh')]
        if f=='thermal':
            mass,heat,eta,aux=a
            station=mass*heat*eta*aux/36000
            return [(station*(100/aux-1),'MW')]
        if f=='line':
            p,v,pf,r,x=a
            q=p*((100/pf)**2-1).sqrt()
            i=((p*p+q*q)/(3*v*v)).sqrt()
            return [(i,'A'),((p*r+q*x)/v,'V')]
        if f=='transformer':
            s,h,l,w,fe,cu,pf=a
            loss=24*fe+cu*(h*h*w+l*l*(24-w))/10000
            energy=s*pf*(h*w+l*(24-w))/10000
            return [(loss,'kWh'),(100-100*loss/(energy+loss),'%')]
        if f=='capacitor':
            p,cos1,cos2=a
            return [(((p*100/cos1)**2-p*p).sqrt()-((p*100/cos2)**2-p*p).sqrt(),'kvar')]
        raise Hold('family')
