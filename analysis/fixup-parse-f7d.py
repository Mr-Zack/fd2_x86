import struct, sys
d=open('/home/hatch/workspace/fd2/FD2.EXE','rb').read()
PT=0x27cfb            # fixup page table: 71 u32 entries + sentinel
REC=0x27e1b           # fixup records start
entries=[struct.unpack_from("<I",d,PT+4*i)[0] for i in range(72)]
print("entries[70]=",hex(entries[70]),"sentinel entries[71]=",hex(entries[71]))
print("non-monotonic pairs:",[(i,hex(entries[i]),hex(entries[i+1])) for i in range(71) if entries[i]>entries[i+1]])
print("empty pages:",[i for i in range(71) if entries[i]==entries[i+1]])
OBJBASE={1:0x10000,2:0x50000,3:0x60000}
def parse_page(p):
    recs=[]
    s=REC+entries[p]; e=REC+entries[p+1]
    o=s
    while o<e:
        start=o
        srctype=d[o]; flags=d[o+1]; o+=2
        src_off=struct.unpack_from("<H",d,o)[0]; o+=2
        if flags&0x01:
            tobj=struct.unpack_from("<H",d,o)[0]; o+=2
        else:
            tobj=d[o]; o+=1
        if flags&0x10:  # ordinal target, no offset
            toff=None
        elif flags&0x02:
            toff=struct.unpack_from("<I",d,o)[0]; o+=4
        else:
            toff=struct.unpack_from("<H",d,o)[0]; o+=2
        add=None
        if flags&0x04:
            add=struct.unpack_from("<H",d,o)[0]; o+=2
        elif flags&0x08:
            add=struct.unpack_from("<I",d,o)[0]; o+=4
        recs.append(dict(srctype=srctype,flags=flags,src_off=src_off,tobj=tobj,toff=toff,add=add,raw=d[start:o].hex()))
    return recs, e-s
total=0
allrecs={}
for p in range(71):
    r,n=parse_page(p)
    total+=len(r)
    allrecs[p]=r
print("total records:",total)
# query helper: VA -> (page, src_off); find record with that src_off
def query(va,label):
    p=(va-0x10000)//0x1000; s=(va-0x10000)%0x1000
    hits=[r for r in allrecs[p] if r['src_off']==s]
    print(f"{label}: VA {hex(va)} page {p} src_off {hex(s)} -> {hits}")
    if hits:
        for h in hits:
            lin=OBJBASE.get(h['tobj'],0)+(h['toff'] or 0) if h['toff'] is not None else None
            print(f"    target obj {h['tobj']} off {hex(h['toff']) if h['toff'] is not None else None} -> runtime linear {hex(lin) if lin is not None else None} srctype {h['srctype']} flags {hex(h['flags'])} add {h['add']} raw {h['raw']}")
    return hits
# LEA EDX,[0x2ad] in 4e8bc: opcode at 0x4e8c9 (8D 15 AD 02 00 00), disp32 at 0x4e8cb
query(0x4e8cb,"4e8bc LEA disp32 (weapon base 0x2ad)")
query(0x4e8c9,"4e8bc LEA opcode")
# LEA EDX,[0x1646] in 4e8a5: opcode 0x4e8b2, disp32 0x4e8b4
query(0x4e8b4,"4e8a5 LEA disp32 (move rec base 0x1646)")
query(0x4e8b2,"4e8a5 LEA opcode")
# ADD EAX,[0x60] in 4e4be: opcode 0x4e4cb (03 05 60 00 00 00), disp32 0x4e4cd
query(0x4e4cd,"4e4be ADD [0x60] disp32 (terrain ptr var)")
query(0x4e4cb,"4e4be ADD opcode")
# MOV ESI,[0x3a45] in 18890 at 0x188d1 (8B 35 45 3A 00 00), disp32 0x188d3
query(0x188d3,"18890 MOV ESI,[0x3a45] disp32 (unit array)")
# MOV EAX,[0x3ab1] in 18890? find: local_14 = _DAT_00003ab1 -- check f7d listing for addr; use 0x18960/0x18969 from prior report (MOV EAX,[0x3ab1]/[0x3ab5])
query(0x18960,"18890 MOV ?,[0x3ab1] cursor X (approx addr)")
query(0x18969,"18890 MOV ?,[0x3ab5] cursor Y (approx addr)")
# count fixups by target object
from collections import Counter
c=Counter(); ct=Counter()
for p,rs in allrecs.items():
    for r in rs:
        c[r['tobj']]+=1; ct[r['srctype']]+=1
print("fixups by target obj:",dict(c))
print("fixups by srctype:",dict(ct))
# how many fixups target obj3? sample some obj3 targets
o3=[(p,r) for p,rs in allrecs.items() for r in rs if r['tobj']==3]
print("obj3-target fixups:",len(o3),"sample:",o3[:10])
# distribution of target offsets for obj2 and obj3
import statistics
for obj in (1,2,3):
    offs=[r['toff'] for p,rs in allrecs.items() for r in rs if r['tobj']==obj and r['toff'] is not None]
    if offs:
        print(f"obj{obj}: n={len(offs)} min={hex(min(offs))} max={hex(max(offs))}")

print("=== extra queries ===")
# obj2:0x3a69 file 0x78a7d -> page (0x78a7d-0x36014)//0x1000=66, src_off 0xa69; the disp32 operand of MOV EAX,[0x3a69] in 12e38 at VA 0x12e86: page (0x12e86-0x10000)//0x1000=2, src_off 0xe86; operand disp at 0x12e88
query(0x12e88,"12e38 MOV EAX,[0x3a69] disp32 (terrain tbl ptr var)")
query(0x12e5e,"12e38 MOV EBX,[0x3a51] disp32 (range buf ptr)")
# 18890: PUSH [0x3a69] at 0x18930: operand disp at 0x18932?
query(0x18932,"18890 PUSH [0x3a69] disp32 (approx)")
# check all fixups whose target obj==3 and toff in [0x1600..0x1700] (move rec area) or toff==0x60
for p,rs in allrecs.items():
    for r in rs:
        if r['tobj']==3 and r['toff'] is not None and (0x1600<=r['toff']<0x1700 or r['toff']==0x60 or 0x2a0<=r['toff']<0x2c0):
            print("obj3-area fixup: page",p,"src",hex(r['src_off']),"srctype",r['srctype'],"toff",hex(r['toff']),"raw",r['raw'])
