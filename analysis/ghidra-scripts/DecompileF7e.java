import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceManager;
import ghidra.app.script.GhidraScript;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.Iterator;

// F7 static-2 round (2026-12-03), part E: cursor-step functions (p1 arrows),
// 14742 confirm helper, 4e5cc/4e751 path DFS, 1f183 move-type override,
// 12d7b, 145cd/146d1, 134e4/13512/13a44, plus DATA xrefs to 0x3a69 (terrain
// table pointer var) and 0x3a51 (range buffer pointer var) to find who writes
// them, and the functions containing the 4e8a5 call sites.
// Writes to ~/workspace/fd2_x86/analysis/decompile-f7e-2026-12-03.txt
public class DecompileF7e extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-f7e-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x11b48L, 0x11b9bL, 0x11c59L, 0x11bfaL, 0x14742L,
            0x4e5ccL, 0x4e751L, 0x1f183L, 0x12d7bL,
            0x145cdL, 0x146d1L, 0x134e4L, 0x13512L, 0x13a44L,
            0x149f8L, 0x168b6L,
        };
        long[] callSites = { 0x14bdbL, 0x116dcL, 0x14854L, 0x1417bL, 0x142edL, 0x1569bL, 0x159a7L, 0x14c3aL, 0x14c7dL, 0x14e9fL, 0x141b0L, 0x14ec4L };
        long[] dataAddrs = { 0x3a69L, 0x3a51L, 0x3a45L, 0x60L };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            w.println("===== DATA xrefs (all refs incl. writes) =====");
            ReferenceManager rm = currentProgram.getReferenceManager();
            Listing listing = currentProgram.getListing();
            for (long da : dataAddrs) {
                w.println("--- refs to 0x" + Long.toHexString(da) + " ---");
                try {
                    Address a = toAddr(da);
                    Iterator<Reference> it = rm.getReferencesTo(a);
                    int n = 0;
                    while (it.hasNext() && n < 80) {
                        Reference r = it.next();
                        Address from = r.getFromAddress();
                        Instruction ins = listing.getInstructionAt(from);
                        w.println("  from " + from + " type=" + r.getReferenceType()
                                + " ins=" + (ins == null ? "(none)" : ins.toString()));
                        n++;
                    }
                    if (n == 0) w.println("  (none)");
                } catch (Exception e) {
                    w.println("  EXCEPTION: " + e);
                }
            }
            w.println();
            w.println("===== functions containing 4e8a5/4e4f6/13488 call sites =====");
            for (long cs : callSites) {
                try {
                    Address a = toAddr(cs);
                    Function f = currentProgram.getFunctionManager().getFunctionContaining(a);
                    Instruction ins = listing.getInstructionAt(a);
                    w.println("callsite 0x" + Long.toHexString(cs) + " ins=" + (ins == null ? "(none)" : ins.toString())
                            + " in function=" + (f == null ? "NONE" : f.getName() + " @ " + f.getEntryPoint()));
                } catch (Exception e) {
                    w.println("callsite 0x" + Long.toHexString(cs) + " EXCEPTION: " + e);
                }
            }
            w.println();
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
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
                println("DecompileF7e: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileF7e: done");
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
