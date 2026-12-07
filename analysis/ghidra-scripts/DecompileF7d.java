import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceManager;
import ghidra.app.script.GhidraScript;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.Iterator;

// F7 static-2 round (2026-12-03): FULL listings (no 40/60-instruction cap) for
// Case C entry (18890/18b84/115b6), flags (18d8c), terrain cost (4e8a5/4e8bc/
// 4e4be/4e390/4e42c/4e4f6/4e5cc/4e751), walking (13488/12cea), map keys (117e7),
// plus memory blocks, raw bytes at candidate data VAs, and xrefs to key fns.
// Writes to ~/workspace/fd2_x86/analysis/decompile-f7d-2026-12-03.txt
public class DecompileF7d extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-f7d-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x18890L, 0x18b84L, 0x18d8cL, 0x115b6L,
            0x4e8a5L, 0x4e8bcL, 0x4e4beL, 0x4e390L, 0x4e42cL, 0x4e4f6L,
            0x4e5ccL, 0x4e751L, 0x13488L, 0x12ceaL, 0x117e7L,
            0x1b722L, 0x1b83dL, 0x14818L, 0x12e38L, 0x1b8a6L, 0x1c269L,
            0x145cdL, 0x146d1L, 0x12c0dL, 0x12dacL, 0x34894L,
            0x173e7L, 0x1741cL, 0x177fcL, 0x190acL, 0x13512L, 0x13a44L,
            0x4df4cL, 0x3706eL, 0x10620L, 0x18c6dL, 0x4e381L, 0x4e31cL,
            0x1297dL, 0x1f183L, 0x149f8L, 0x168b6L, 0x11aa8L,
        };
        long[] xrefs = { 0x4e8bcL, 0x4e8a5L, 0x4e4f6L, 0x13488L, 0x115b6L, 0x18d8cL, 0x18890L, 0x4e4beL, 0x12ceaL, 0x4e390L, 0x14818L };
        long[] datav = { 0x2adL, 0x1646L, 0x32adL, 0x3a45L, 0x60L, 0x602adL, 0x502adL, 0x51646L, 0x1a83L, 0x1ed5L, 0x3f12L, 0x3ab1L, 0x3ab5L, 0x1a12L, 0x1a2aL };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            w.println("===== memory blocks =====");
            for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
                w.println("block name=" + b.getName() + " start=" + b.getStart() + " end=" + b.getEnd()
                        + " size=" + b.getSize() + " r=" + b.isRead() + " w=" + b.isWrite() + " x=" + b.isExecute()
                        + " init=" + b.isInitialized());
            }
            w.println();
            w.println("===== raw bytes at candidate data VAs =====");
            for (long v : datav) {
                w.print(String.format("VA 0x%x: ", v));
                try {
                    Address a = toAddr(v);
                    byte[] buf = new byte[64];
                    int n = currentProgram.getMemory().getBytes(a, buf);
                    if (n < 0) {
                        w.println("getBytes returned " + n);
                    } else {
                        StringBuilder sb = new StringBuilder();
                        for (int i = 0; i < n; i++) sb.append(String.format("%02x", buf[i]));
                        w.println("n=" + n + " hex=" + sb.toString());
                        // printable ASCII view
                        StringBuilder asc = new StringBuilder();
                        for (int i = 0; i < n; i++) {
                            char c = (char) (buf[i] & 0xff);
                            asc.append((c >= 32 && c < 127) ? c : '.');
                        }
                        w.println("  ascii=" + asc.toString());
                    }
                } catch (Exception e) {
                    w.println("EXCEPTION: " + e);
                }
            }
            w.println();
            w.println("===== xrefs =====");
            ReferenceManager rm = currentProgram.getReferenceManager();
            for (long x : xrefs) {
                w.println("--- xrefs to 0x" + Long.toHexString(x) + " ---");
                try {
                    Address a = toAddr(x);
                    Iterator<Reference> it = rm.getReferencesTo(a);
                    int n = 0;
                    while (it.hasNext() && n < 60) {
                        Reference r = it.next();
                        w.println("  from " + r.getFromAddress() + " type=" + r.getReferenceType());
                        n++;
                    }
                    if (n == 0) w.println("  (none)");
                } catch (Exception e) {
                    w.println("  EXCEPTION: " + e);
                }
            }
            w.println();
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                Listing listing = currentProgram.getListing();
                if (f != null) {
                    InstructionIterator iit = listing.getInstructions(f.getBody(), true);
                    int n = 0;
                    w.println("--- FULL listing (" + f.getName() + ") ---");
                    while (iit.hasNext()) {
                        Instruction ins = iit.next();
                        w.println(ins.getAddress() + "  " + ins.toString());
                        n++;
                    }
                    w.println("--- instruction count: " + n + " ---");
                    w.println("--- decompile ---");
                    String c = decompileOne(f);
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                } else {
                    InstructionIterator iit = listing.getInstructions(a, true);
                    int n = 0;
                    w.println("--- first 80 instructions (no function) ---");
                    while (iit.hasNext() && n < 80) {
                        Instruction ins = iit.next();
                        w.println(ins.getAddress() + "  " + ins.toString());
                        n++;
                    }
                }
                w.println();
                w.flush();
                println("DecompileF7d: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileF7d: done");
    }

    private String decompileOne(Function f) {
        try {
            DecompInterface decomp = new DecompInterface();
            decomp.openProgram(currentProgram);
            DecompileResults res = decomp.decompileFunction(f, 60, new ConsoleTaskMonitor());
            if (res == null || res.getDecompiledFunction() == null) {
                return null;
            }
            return res.getDecompiledFunction().getC();
        } catch (Exception e) {
            return "DECOMPILE_EXCEPTION: " + e;
        }
    }
}
