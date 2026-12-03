import struct
from collections import deque

# --- load tables ---
exe=open('/home/hatch/workspace/fd2/FD2.EXE','rb').read()
# move records: obj3:0x1646 -> file 0x7a65a, 20 bytes each
MOVE_BASE=0x7a65a
def move_rec(idx): return list(exe[MOVE_BASE+idx*20:MOVE_BASE+(idx+1)*20])

def dat_entries(path):
    d=open(path,'rb').read()
    assert d[:6]==b'LLLLLL'
    offs=[]; i=0
    while True:
        o=struct.unpack_from("<I",d,6+4*i)[0]
        if o>=len(d) or (offs and o<=offs[-1]): break
        offs.append(o); i+=1
    offs.append(len(d))  # sentinel = EOF
    return d, offs
# FDFIELD entry 9 (map), FDSHAP entry 7 (terrain table)
fd, fd_offs = dat_entries('/home/hatch/workspace/fd2/FDFIELD.DAT')
fs, fs_offs = dat_entries('/home/hatch/workspace/fd2/FDSHAP.DAT')
map_off=fd_offs[9]; w,h=struct.unpack_from("<HH",fd,map_off)
cells=[struct.unpack_from("<I",fd,map_off+4+4*i)[0] for i in range(w*h)]
terr_off=fs_offs[7]; terr_len=fs_offs[8]-fs_offs[7]
print(f"map {w}x{h}, FDSHAP entry7 len={terr_len} (={terr_len//4} records)")
frames=sorted(set(c & 0x3FF for c in cells))
print("frames present in map:", frames, "max:", max(frames))
# terrain class per frame present
tclass={}
for f in frames:
    assert f*4+1 < terr_len, f"frame {f} beyond terrain table ({terr_len//4} recs)"
    tclass[f]=fs[terr_off+f*4+1]
print("frame -> class (byte1 of FDSHAP e7):")
for f in frames:
    rec=list(fs[terr_off+f*4:terr_off+f*4+4])
    print(f"  frame {f:3d}: rec={rec} class={rec[1]}")
# enemy / ally positions (save coords, verified)
allies=[(10,16),(10,17),(9,17),(9,18),(11,17),(11,18),(10,18)]
enemies=[(12,2),(9,1),(10,2),(5,2),(8,4),(14,2),(12,4),(6,4),(7,3),(11,3),(13,3),(8,2),(9,3),(10,4),(13,5),(9,5),(7,5)]

def flood(sx,sy,mv,move_idx):
    """4e390/4e42c/4e4be semantics. Returns dict (x,y)->remaining (signed, -1=unvisited)."""
    rec=move_rec(move_idx)
    # flags: 0x40 on enemy cells, 0x80 on their 4-neighbours (145cd(1)+14625/146a7)
    flags={}
    for (ex,ey) in enemies:
        flags[(ex,ey)]=flags.get((ex,ey),0)|0x40
        for nx,ny in ((ex-1,ey),(ex+1,ey),(ex,ey-1),(ex,ey+1)):
            if 0<=nx<w and 0<=ny<h: flags[(nx,ny)]=flags.get((nx,ny),0)|0x80
    rem={}; rem[(sx,sy)]=mv
    # Dijkstra-like max-remaining (DFS order irrelevant for final max-remaining)
    dq=deque([(sx,sy)])
    while dq:
        x,y=dq.popleft()
        cur=rem[(x,y)]
        for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            if not (0<=nx<w and 0<=ny<h): continue
            f=flags.get((nx,ny),0)
            if f & 0x40: continue
            fr=cells[ny*w+nx] & 0x3FF
            cost=rec[tclass[fr]]
            new=cur-cost
            if new<0: continue
            if f & 0x80: new=0
            old=rem.get((nx,ny),-1)
            if new>old:
                rem[(nx,ny)]=new; dq.append((nx,ny))
    return rem

def display_set(sx,sy,mv,move_idx):
    rem=flood(sx,sy,mv,move_idx)
    # 146d1(1): ally cells (except self) budget reset to 0xFF -> not highlighted
    out=set()
    for (x,y),r in rem.items():
        if (x,y) in allies and (x,y)!=(sx,sy): continue
        out.add((x,y))
    return out

# --- validate against measured set A (IMPLEMENT-PLAN 5.1): u1 (10,17) MV=4 moveIdx 5 ---
measured=set()
for y,cells_x in {13:[10],14:[9,10,11],15:[8,9,10,11,12],16:[7,8,9,11],17:[6,7,8,10]}.items():
    for x in cells_x: measured.add((x,y))
sim=display_set(10,17,4,5)
print("\nSET A validation (u1 (10,17) MV=4 moveIdx5):")
print(" simulated n=",len(sim)," measured n=",len(measured))
print(" missing (measured but not simulated):", sorted(measured-sim))
print(" extra (simulated but not measured):", sorted(sim-measured))
print(" MATCH" if sim==measured else " MISMATCH")
# per-row simulated
for y in range(12,20):
    print(f" row {y}: sim={sorted(x for (x,yy) in sim if yy==y)}")
# --- row 19 predictions (real model) ---
print("\nROW 19 predictions (real tables):")
for (sx,sy,mv,mi,label) in [(10,17,4,5,"u1 (10,17) MV4"),(10,18,4,1,"u6 (10,18) MV4")]:
    s=display_set(sx,sy,mv,mi)
    print(f" {label}: row19 highlighted:", sorted(x for (x,yy) in s if yy==19))
    for (x,y) in [(8,19),(9,19),(10,19),(11,19),(12,19)]:
        fr=cells[y*w+x]&0x3FF
        print(f"   ({x},{y}) frame={fr} class={tclass[fr]} cost(u{label[1]} rec)={move_rec(mi)[tclass[fr]]} highlighted={((x,y) in s)}")
# --- target-count flood check (14818, moveRec 0, all costs 1) ---
def count_targets(cx,cy,rng,minR):
    rec=move_rec(0)
    rem={(cx,cy):rng}; dq=deque([(cx,cy)])
    flags={}
    for (ex,ey) in enemies:
        flags[(ex,ey)]=flags.get((ex,ey),0)|0x40
        for nx,ny in ((ex-1,ey),(ex+1,ey),(ex,ey-1),(ex,ey+1)):
            if 0<=nx<w and 0<=ny<h: flags[(nx,ny)]=flags.get((nx,ny),0)|0x80
    while dq:
        x,y=dq.popleft(); cur=rem[(x,y)]
        for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            if not (0<=nx<w and 0<=ny<h): continue
            if flags.get((nx,ny),0)&0x40: continue
            new=cur-1
            if new<0: continue
            if flags.get((nx,ny),0)&0x80: new=0
            if new>rem.get((nx,ny),-1): rem[(nx,ny)]=new; dq.append((nx,ny))
    # minR exclusion: Manhattan < minR -> 0xFF
    n=0
    for (ex,ey) in enemies:
        if (ex,ey) in rem and abs(ex-cx)+abs(ey-cy)>=minR: n+=1
    return n
print("\n14818 count checks (Case A, moveRec0):")
print(" u1 (10,17) rng1 minR1:", count_targets(10,17,1,1))
print(" u2/L (9,17) rng2 minR1:", count_targets(9,17,2,1))
print(" u5 (11,18) rng4 minR2:", count_targets(11,18,4,2))
print(" L after walk to (9,7) rng2 minR1:", count_targets(9,7,2,1), "(expect >=1: enemy (9,5) dist 2)")
print(" L after walk to (9,6) rng2 minR1:", count_targets(9,6,2,1), "(expect >=1: enemy (9,5) dist 1)")
