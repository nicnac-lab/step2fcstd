import os
W = os.environ.get("WORKDIR", os.getcwd())   # folder holding KindleStand.stp and outputs
import FreeCAD as App, Part
s=Part.Shape(); s.read(os.path.join(W, "KindleStand.stp"))
sol=s.Solids
for x in sol: print("solid vol %.4f"%x.Volume, x.BoundBox)
f=sol[0].fuse(sol[1:]).removeSplitter()
print("fused vol %.4f area %.4f"%(f.Volume,f.Area), f.BoundBox, "nsolids",len(f.Solids))
f.exportBrep(os.path.join(W, "ref.brep"))
