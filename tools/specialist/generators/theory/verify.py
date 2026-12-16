"""Independent checks from displayed quantities, without generated intermediate values."""
from math import pi,sqrt,hypot
from ..verify import Hold

def compute(f,d):
    if f=='thevenin':
        e,r,s=d
        conductance=1/r+1/s
        short=e/r
        return [(short/conductance,'V'),((short/2)**2/conductance,'W')]
    if f=='bridge':
        a,b,c=d
        return [(c/(a/(a+b))-c,'Ω')]
    if f=='parallel_dc':
        i,a,b=d
        return [(i/(1+a/b),'A')]
    if f=='capacitors':
        a,b,u=d
        q=u/(1/a+1/b)
        return [(q/a,'V'),((q*q/a+q*q/b)/2,'μJ')]
    if f=='dielectric':
        c,u,k,n=d
        return [(c*u*u*k/(2*n),'μJ')]
    if f=='magnet':
        n,i,r=d
        phi=n*i/(r*1000)
        return [(phi*1000,'mWb'),(n*phi*i/2*1000,'mJ')]
    if f=='force':
        b,l,y=d
        return [(100*y/l/b,'A')]
    if f=='induction':
        n,a,b,t=d
        return [(abs(n*a-n*b)/t,'V')]
    if f in ('series','rl','rc','parallel_ac'):
        if f=='series':
            u,r,hertz,l,c=d
            omega=2*pi*hertz
            z=r+1j*omega*l/1000+1/(1j*omega*c/1e6)
            i=u/z
            return [(abs(i),'A'),((u*i.conjugate()).real,'W')]
        u,r,x,z=d
        omega=2*pi*x
        react=omega*z/1000 if f=='rl' else -1e6/(omega*z)
        i=u/r+u/complex(0,react) if f=='parallel_ac' else u/complex(r,react)
        if f=='parallel_ac':return [(abs(u/i),'Ω')]
        return [(100*(u*i.conjugate()).real/(u*abs(i)),'%')] if f=='rl' else [((u*i.conjugate()).imag,'var')]
    if f=='resonance':
        from tools.specialist.resonance import solve
        u,r,l,w=d
        m=solve(dict(U=[str(u),'V'],R=[str(r),'Ω'],r=['0','Ω'],L=[str(l),'mH'],W=[str(w),'V'],convention='rms:+jwt:a->b:0'))
        return [(float(m.hz),'Hz')]
    if f=='star':
        v,r,x=d
        i=v/sqrt(3)/complex(r,x)
        return [(abs(i),'A'),(3*abs(i)**2*r,'W')]
    if f=='delta':
        v,r=d
        return [(3*v*v/r/(sqrt(3)*v),'A')]
    if f=='yd':
        v,i=d
        return [(3*v*v/(sqrt(3)*v*i),'Ω')]
    if f=='shunt':
        r,i,n=d
        return [(1/((n*i)/(r*i)-1/r),'Ω')]
    if f=='multiplier':
        r,i,u=d
        return [((u*1000-r*i)/i,'Ω')]
    if f=='meters':
        a,b=d
        return [(a+b,'kW'),(sqrt(3*a*a-6*a*b+3*b*b),'kvar')]
    if f in ('invert','noninvert'):
        r,s,u=d
        out=-s*u/r if f=='invert' else u/(r/(s+r))
        return [(out/u,'倍'),(out,'V')]
    raise Hold('unsupported')
