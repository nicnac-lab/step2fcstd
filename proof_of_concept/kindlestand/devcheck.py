import os
W = os.environ.get("WORKDIR", os.getcwd())   # folder holding KindleStand.stp and outputs
import Part, FreeCAD as App
ref=Part.Shape(); ref.read(os.path.join(W, "ref.brep"))
new=Part.Shape(); new.read(os.path.join(W, "new.brep"))
def sweep(A,B,label,N=12):
    worst=[]
    for i,f in enumerate(A.Faces):
        u0,u1,v0,v1=f.ParameterRange; m=0; mp=None
        for a in range(N+1):
            for b in range(N+1):
                u=u0+(u1-u0)*a/N; v=v0+(v1-v0)*b/N
                if not f.isPartOfDomain(u,v): continue
                p=f.valueAt(u,v); d=B.distToShape(Part.Vertex(p))[0]
                if d>m: m,mp=d,p
        worst.append((m,i,f.Surface.__class__.__name__,f.Area,mp))
    worst.sort(reverse=True)
    print(f"--- {label}: faces={len(A.Faces)}")
    for w in worst[:10]: print("  dev %.4f  face%d %s area %.2f at %s"%(w[0],w[1],w[2],w[3],None if w[4] is None else tuple(round(c,2) for c in w[4])))
    big=[w for w in worst if w[0]>0.01]
    print("  faces >0.01mm:",len(big), " total area of those: %.1f"%sum(w[3] for w in big), " max %.4f"%worst[0][0])
sweep(ref,new,"original surface -> rebuild")
sweep(new,ref,"rebuild surface -> original")
