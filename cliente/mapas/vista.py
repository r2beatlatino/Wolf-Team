"""Dibuja un mapa .dat en una imagen, sin abrir el juego: caras, texturas y las luces ya horneadas en cada vertice.
Solo para previsualizar y para hacer las imagenes del menu. lee(nombre) devuelve un archivo del wolf.xfs."""
import io, math, struct
import numpy as np
from PIL import Image
T = {}
NB = np.array([176, 200, 214.0])
CIELO = [150, 180, 205.0], [215, 226, 232.0]                  # arriba y en el horizonte


def textura(lee, n):
    """La textura del juego (DXT1) en cinco tamanos."""
    b = lee('root/' + n.replace('\\', '/').lower()); w, h = struct.unpack_from('<HH', b, 8)
    if b[26] != 4: raise ValueError(f'{n}: solo se dibujan texturas DXT1')
    sz = w * h // 2; cab = struct.pack('<4s7I44x2I4s5I5I', b'DDS ', 124, 0x81007, h, w, sz, 0, 1, 32, 4, b'DXT1', 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
    im = Image.open(io.BytesIO(cab + b[164:164 + sz])).convert('RGB')
    return [np.asarray(im.resize((max(1, w >> k), max(1, h >> k)), Image.BOX), float) for k in range(5)]


def render(m, lee, ojo, mira, fov, W, H, niebla=True, ss=2, cielo=True):
    """El mapa visto desde 'ojo'. Con cielo=False devuelve RGBA con el fondo transparente."""
    W*=ss;H*=ss; ojo=np.array(ojo,float); f=np.array(mira,float)-ojo; f/=np.linalg.norm(f); up=np.array([0,1.,0]) if abs(f[1])<.99 else np.array([0,0,1.])
    d=np.cross(up,f); d/=np.linalg.norm(d); u=np.cross(f,d); k=W/2/math.tan(math.radians(fov)/2)
    y=np.linspace(0,1,H)[:,None,None]; img=np.broadcast_to(np.array(CIELO[0])*(1-y)+np.array(CIELO[1])*y,(H,W,3)).copy(); zb=np.zeros((H,W))
    for b in m['bloques']:
        if not b['vertices']: continue
        v=np.array([x[:5] for x in b['vertices']]); col=np.array([[(x[7]>>16)&255,(x[7]>>8)&255,x[7]&255] for x in b['vertices']],float); P=v[:,:3]-ojo
        cam=np.stack([P@d,P@u,P@f],1); off=0
        for s in b['secciones']:
            if s[0] not in T: T[s[0]]=textura(lee,s[0])
            t=T[s[0]]
            for tr in b['triangulos'][off:off+s[3]]:
                ix=list(tr[:3]); pol=[np.concatenate([cam[i],v[i,3:5],col[i]]) for i in ix]
                A,B_,C_=cam[ix]; 
                if np.dot(np.cross(B_-A,C_-A),A)>=0: continue
                if min(q[2] for q in pol)<8:
                    out=[]
                    for i in range(3):
                        a,c=pol[i],pol[(i+1)%3]
                        if a[2]>=8: out.append(a)
                        if (a[2]>=8)!=(c[2]>=8): w=(8-a[2])/(c[2]-a[2]); out.append(a+(c-a)*w)
                    pol=out
                for i in range(1,len(pol)-1):
                    q=np.array([pol[0],pol[i],pol[i+1]]); X=W/2+k*q[:,0]/q[:,2]; Y=H/2-k*q[:,1]/q[:,2]; iz=1/q[:,2]
                    x0,x1=max(0,int(X.min())),min(W-1,int(X.max())+1); y0,y1=max(0,int(Y.min())),min(H-1,int(Y.max())+1)
                    if x0>x1 or y0>y1: continue
                    ar=(X[1]-X[0])*(Y[2]-Y[0])-(X[2]-X[0])*(Y[1]-Y[0])
                    if abs(ar)<1e-6: continue
                    gx,gy=np.meshgrid(np.arange(x0,x1+1)+.5,np.arange(y0,y1+1)+.5)
                    w1=((gx-X[0])*(Y[2]-Y[0])-(X[2]-X[0])*(gy-Y[0]))/ar; w2=((X[1]-X[0])*(gy-Y[0])-(gx-X[0])*(Y[1]-Y[0]))/ar; w0=1-w1-w2
                    z=w0*iz[0]+w1*iz[1]+w2*iz[2]; ok=(w0>=-1e-6)&(w1>=-1e-6)&(w2>=-1e-6)&(z>zb[y0:y1+1,x0:x1+1])
                    if not ok.any(): continue
                    W3=np.stack([w0[ok]*iz[0],w1[ok]*iz[1],w2[ok]*iz[2]],1)/z[ok][:,None]; at=W3@q[:,3:]; dist=1/z[ok]
                    uv=abs(np.linalg.norm(q[1,3:5]-q[0,3:5]))*t[0].shape[1]; px=max(1,math.hypot(X[1]-X[0],Y[1]-Y[0])); lv=int(min(4,max(0,math.log2(max(1,uv/px)))))
                    tt=t[lv]; h,w=tt.shape[:2]; c=tt[(np.floor(at[:,1]*h).astype(int)%h),(np.floor(at[:,0]*w).astype(int)%w)]*at[:,2:5]/128
                    if niebla: g=np.clip((dist-1200)/6300,0,1)[:,None]; c=c*(1-g)+NB*g
                    yy,xx=np.nonzero(ok); img[yy+y0,xx+x0]=np.clip(c,0,255); zb[yy+y0,xx+x0]=z[ok]
            off+=s[3]
    if not cielo: img=np.dstack([img,np.where(zb>0,255,0)])
    return Image.fromarray(img.astype('uint8')).resize((W//ss,H//ss),Image.LANCZOS)
