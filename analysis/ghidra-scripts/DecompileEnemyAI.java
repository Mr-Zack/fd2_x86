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

// F7 enemy-AI round (2026-12-03): main battle loop 25bf4, phase dispatch,
// callers/xrefs of 117e7/25bf4, function-pointer tables at 0x1b19/0x1b91/
// 0x1de9/0x1d71, xrefs to phase globals 0x3c03/0x3ecc.
// Writes to ~/workspace/fd2_x86/analysis/decompile-enemyai-2026-12-03.txt
public class DecompileEnemyAI extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-enemyai-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x25bf4L, 0x25ebbL, 0x26152L, 0x25977L, 0x22e5cL,
            0x1e292L, 0x13565L, 0x17aedL, 0x2000aL, 0x16f55L,
            0x11aa8L, 0x12d7bL, 0x4e381L, 0x25a96L, 0x11cacL,
            0x1f04aL, 0x2e2b0L, 0x2f7b6L, 0x4ebe3L,
        };
        long[] xrefs = { 0x117e7L, 0x25bf4L, 0x25ebbL, 0x26152L, 0x25977L, 0x22e5cL,
                         0x3c03L, 0x3eccL, 0x18890L, 0x13488L, 0x4e4f6L, 0x14818L, 0x2e2b0L };
        long[] datav = { 0x1b19L, 0x1b91L, 0x1de9L, 0x1d71L, 0x1e63L, 0x3c03L, 0x3eccL,
                         0x3a45L, 0x3bebL, 0x3ae9L, 0x1a8fL, 0x3ec8L };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            w.println("===== raw bytes / u32 tables at candidate VAs =====");
            for (long v : datav) {
                w.print(String.format("VA 0x%x: ", v));
                try {
                    Address a = toAddr(v);
                    byte[] buf = new byte[128];
                    int n = currentProgram.getMemory().getBytes(a, buf);
                    if (n < 0) {
                        w.println("getBytes returned " + n);
                    } else {
                        StringBuilder sb = new StringBuilder();
                        for (int i = 0; i < n; i++) sb.append(String.format("%02x", buf[i]));
                        w.println("n=" + n + " hex=" + sb.toString());
                        StringBuilder u32 = new StringBuilder(" u32le=[");
                        for (int i = 0; i + 3 < n; i += 4) {
                            long val = ((buf[i] & 0xffL)) | ((buf[i+1] & 0xffL) << 8)
                                     | ((buf[i+2] & 0xffL) << 16) | ((buf[i+3] & 0xffL) << 24);
                            u32.append(String.format("0x%x,", val));
                        }
                        u32.append("]");
                        w.println(u32.toString());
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
                    int count = 0;
                    while (it.hasNext() && count < 200) {
                        Reference r = it.next();
                        w.println("  from=" + r.getFromAddress() + " type=" + r.getReferenceType()
                                + " func=" + getFunctionContaining(r.getFromAddress()));
                        count++;
                    }
                    w.println("  total shown=" + count);
                } catch (Exception e) {
                    w.println("  EXCEPTION: " + e);
                }
            }
            w.println();
            DecompInterface decomp = new DecompInterface();
            decomp.openProgram(currentProgram);
            Listing listing = currentProgram.getListing();
            for (long t : targets) {
                w.println("########## target 0x" + Long.toHexString(t) + " ##########");
                try {
                    Address a = toAddr(t);
                    Function f = listing.getFunctionContaining(a);
                    if (f == null) {
                        w.println("NO FUNCTION at 0x" + Long.toHexString(t));
                        continue;
                    }
                    w.println("function=" + f.getName() + " body=" + f.getBody());
                    w.println("--- listing (first 400 instr) ---");
                    InstructionIterator it = listing.getInstructions(f.getBody(), true);
                    int n = 0;
                    while (it.hasNext() && n < 400) {
                        Instruction ins = it.next();
                        w.println(ins.getAddress() + "  " + ins.toString());
                        n++;
                    }
                    w.println("--- decompile ---");
                    DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
                    if (res != null && res.getDecompiledFunction() != null) {
                        w.println(res.getDecompiledFunction().getC());
                    } else {
                        w.println("DECOMPILE FAILED: " + (res == null ? "null" : res.getErrorMessage()));
                    }
                } catch (Exception e) {
                    w.println("EXCEPTION: " + e);
                    e.printStackTrace(w);
                }
                w.println();
            }
            decomp.dispose();
        }
    }
}
