import struct
BASE=2000000000
def p31(b):
    n=b[1]; o=2; out=[]
    for _ in range(n):
        key,code=struct.unpack_from('<IH',b,o); z=b[o+6:o+14]; L=b[o+14]; date=b[o+15:o+15+L].decode(); o2=o+15+L
        days,u1,flag=struct.unpack_from('<HBB',b,o2); out.append(dict(key=key,code=code,z=z.hex(),date=date,days=days,u=u1,flag=flag)); o=o2+4
    return out,b[o:]
def p37(b):
    one,n=struct.unpack_from('<II',b,1); o=9; out=[]
    for _ in range(n):
        key,code=struct.unpack_from('<IH',b,o); L=b[o+6]; date=b[o+7:o+7+L].decode(); o2=o+7+L
        days,u=struct.unpack_from('<HH',b,o2); out.append(dict(key=key,code=code,date=date,days=days,u=u)); o=o2+4
    return one,out,b[o:]
def p35(b):
    cap,n=b[1],b[2]; out=[]
    for k in range(n):
        o=3+39*k; s=b[o:o+39]
        out.append(dict(idx=s[0],st=s[1],key=struct.unpack_from('<I',s,2)[0],u=s[6],key2=struct.unpack_from('<I',s,7)[0],rest=s[11:].hex().strip('0')))
    return cap,out,b[3+39*n:]
def pset(seg):
    # 88/89 bytes: idx, [extra], 3x(u32,u8), 17xu32, u32 char, u8
    w=[(struct.unpack_from('<I',seg,5*i)[0],seg[5*i+4]) for i in range(3)]
    c=list(struct.unpack_from('<17I',seg,15)); ch,last=struct.unpack_from('<IB',seg,15+68)
    f=lambda k: (k-BASE) if k else 0
    return dict(w=[(hex(f(k)),u) for k,u in w],c=[hex(f(k)) for k in c],ch=hex(f(ch)),last=last)
def p33(b):
    n=b[1]; return [dict(idx=b[2+90*i],x=b[3+90*i],**pset(b[4+90*i:4+90*i+88])) for i in range(n)], b[2+90*n:]
def p14(b):
    n=b[0]; return [dict(idx=b[1+89*i],**pset(b[2+89*i:2+89*i+88])) for i in range(n)], b[1+89*n:]
def pwallet1d(b):
    return struct.unpack_from('<B7I',b,0)
