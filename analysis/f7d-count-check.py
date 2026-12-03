import struct
from collections import deque
def dat_entries(path):
    d=open(path,'rb').read(); offs=[]; i=0
    while True:
        o=struct.unpack_from("<I",d,6+4*i)[0]
        if o>=len(d) or (offs and o<=offs[-1]): break
        offs.append(o); i+=1
    offs.append(len(d)); return d, offs
fd, fd_offs = dat_entries('/home/hatch/workspace/fd2/FDFIELD.DAT')
map_off=fd_offs[9]; w,h=struct.unpack_from("<HH",fd,map_off)
cells=[struct.unpack_from("<I",fd,map_off+4+4*i)[0] for i in range(w*h)]
enemies=[(12,2),(9,1),(10,2),(5,2),(8,4),(14,2),(12,4),(6,4),(7,3),(11,3),(13,3),(8,2),(9,3),(10,4),(13,5),(9,5),(7,5)]
def count14818(cx,cy,rng,minR):
    # 14818: clean buffer (4df4c stripped 0x40/0x80; no 145cd inside 18d8c/14818)
    # flood moveRec0 (all costs 1), budget=rng; then count enemy units whose cell
    # budget != 0xFF and Manhattan >= minR
    rem={(cx,cy):rng}; dq=deque([(cx,cy)])
    while dq:
        x,y=dq.popleft(); cur=rem[(x,y)]
        for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            if not (0<=nx<w and 0<=ny<h): continue
            new=cur-1
            if new<0: continue
            if new>rem.get((nx,ny),-1): rem[(nx,ny)]=new; dq.append((nx,ny))
    n=0; hit=[]
    for (ex,ey) in enemies:
        if (ex,ey) in rem and abs(ex-cx)+abs(ey-cy)>=minR:
            n+=1; hit.append((ex,ey))
    return n, hit
for (cx,cy,rng,minR,note) in [
    (10,17,1,1,"u1 Case A (10,17) rng1"),
    (9,17,2,1,"L (9,17) rng2"),
    (11,18,4,2,"u5 (11,18) rng4 minR2"),
    (9,7,2,1,"L walked to (9,7) rng2 -- enemy (9,5) dist 2"),
    (9,6,2,1,"L walked to (9,6) rng2 -- enemy (9,5) dist 1"),
    (10,6,2,1,"u1 walked to (10,6) rng2 -- enemy (10,4) dist 2, (9,5) dist 2"),
    (9,8,2,1,"L walked to (9,8) rng2 -- nearest enemy (9,5) dist 3"),
]:
    n,hit=count14818(cx,cy,rng,minR)
    print(f"{note}: count={n} hit={hit}")
