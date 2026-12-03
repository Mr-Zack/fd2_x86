import struct, collections, json
p='/home/hatch/workspace/fd2/FDMUS.DAT'
d=open(p,'rb').read()
first=struct.unpack_from('<I', d, 6)[0]
n=(first-6)//4
tab=[struct.unpack_from('<I', d, 6+4*i)[0] for i in range(n)]

def chunks(buf, start):
    pos=start
    while pos+8<=len(buf):
        cid=buf[pos:pos+4]; csz=struct.unpack_from('>I', buf, pos+4)[0]
        yield cid, buf[pos+8:pos+8+csz]
        pos+=8+csz+(csz&1)

def get_evnt(ent):
    timb=None; evnt=None
    for cid,body in chunks(ent,12):
        if cid==b'CAT ':
            for cid2,body2 in chunks(body,4):
                if cid2==b'FORM':
                    for cid3,body3 in chunks(body2,4):
                        if cid3==b'TIMB': timb=body3
                        if cid3==b'EVNT': evnt=body3
    return timb, evnt

def vlq(b,i):
    v=0
    while True:
        x=b[i]; i+=1; v=(v<<7)|(x&0x7f)
        if not x&0x80: break
    return v,i

def parse_evnt(ev):
    i=0; tick=0
    stats=collections.Counter(); tempos=[]; loops=[]; branches=[]
    chans=set(); programs={}; max_tick=0; errs=[]
    note_lens=[]; notes=collections.Counter(); ccvals=collections.defaultdict(set)
    end_tick=None
    while i<len(ev):
        b=ev[i]
        if b<0x80:
            tick+=b; i+=1; max_tick=max(max_tick,tick)
            continue
        if b==0xff:
            mt=ev[i+1]; i+=2
            ln,i=vlq(ev,i)
            data=ev[i:i+ln]; i+=ln
            stats[f'meta{mt:02x}']+=1
            if mt==0x51 and ln==3:
                tempos.append((tick,(data[0]<<16)|(data[1]<<8)|data[2]))
            if mt==0x2f:
                end_tick=tick
                if i!=len(ev): errs.append(f"trailing {len(ev)-i}B after end-of-track")
                break
            continue
        if b in (0xf0,0xf7):
            ln,i=vlq(ev,i); i+=ln; stats[f'sysex{b:02x}']+=1; continue
        status=b; i+=1
        typ=status&0xf0; ch=status&0x0f; chans.add(ch)
        if typ==0x90:
            d1=ev[i]; d2=ev[i+1]; i+=2
            ln,i=vlq(ev,i)   # XMIDI note length (ticks)
            note_lens.append(ln)
            stats['noteon']+=1; notes[(ch,d1)]+=1
        elif typ in (0x80,0xa0,0xb0,0xe0):
            d1=ev[i]; d2=ev[i+1]; i+=2
            if typ==0x80: stats['noteoff']+=1
            elif typ==0xa0: stats['aftertouch']+=1
            elif typ==0xe0: stats['pitchbend']+=1
            else:
                stats[f'cc{d1:02x}']+=1; ccvals[d1].add(d2)
                if d1==116: loops.append((tick,d2))
                if d1==117: branches.append((tick,d2))
        elif typ in (0xc0,0xd0):
            d1=ev[i]; i+=1
            if typ==0xc0: stats['program']+=1; programs[ch]=d1
            else: stats['chanpressure']+=1
        else:
            errs.append(f"unknown status {status:#x} at {i}"); break
    return dict(ticks=max_tick, end_tick=end_tick, tempos=tempos, loops=loops,
                branches=branches, stats=dict(stats), chans=sorted(chans),
                programs=programs, nnotes=sum(notes.values()),
                distinct=len(notes), errs=errs, consumed=i, evlen=len(ev),
                note_len_min=min(note_lens) if note_lens else None,
                note_len_max=max(note_lens) if note_lens else None,
                ccvals={f"{k:02x}":sorted(v) for k,v in ccvals.items()})

PPQ=60
rows=[]
for idx in range(n-1):
    s,e=tab[idx],tab[idx+1]
    ent=d[s:e]
    if ent[:4]!=b'FORM':
        print(f"entry {idx}: PLACEHOLDER"); continue
    timb,evnt=get_evnt(ent)
    cnt=struct.unpack_from('<H', timb, 0)[0]
    pairs=[(timb[2+2*k], timb[3+2*k]) for k in range(cnt)]
    r=parse_evnt(evnt)
    tempo_us = r['tempos'][0][1] if r['tempos'] else 500000
    dur_tempo = r['ticks']*tempo_us/1e6/PPQ
    dur_default = r['ticks']*500000/1e6/PPQ
    bpm = round(60e6/tempo_us,1) if tempo_us else 0
    rows.append(dict(entry=idx, ticks=r['ticks'], tempo_us=tempo_us, bpm=bpm,
        dur_tempo=round(dur_tempo,2), dur_default=round(dur_default,2),
        loops=r['loops'], branches=r['branches'], chans=r['chans'],
        programs=r['programs'], nnotes=r['nnotes'], evlen=len(evnt),
        errs=r['errs'], consumed=r['consumed']))
    print(f"entry {idx}: EVNT={len(evnt)}B consumed={r['consumed']}/{len(evnt)} ticks={r['ticks']} tempo={tempo_us}us bpm={bpm} dur(tempo)={dur_tempo:.2f}s dur(500k)={dur_default:.2f}s")
    print(f"   loops(CC116)={r['loops']} branches(CC117)={r['branches']} ch={r['chans']} prog={r['programs']} notes={r['nnotes']} distinct={r['distinct']} notelen[{r['note_len_min']}..{r['note_len_max']}]")
    print(f"   ccvals={r['ccvals']} stats={r['stats']} errs={r['errs']} end_tick={r['end_tick']}")
json.dump(rows, open('/tmp/f8_xmidi_summary.json','w'), indent=1, default=str)
