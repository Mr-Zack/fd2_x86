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

// F7 enemy-AI round 3 (2026-12-03): enemy-phase driver 13a9f/13e9c/16f55,
// attack driver callers, globals 3c43/3c47/3c4b/3af9 writers, 14b16/37932,
// script-entry 205da/20c6f.
// Writes to ~/workspace/fd2_x86/analysis/decompile-enemyai3-2026-12-03.txt
public class DecompileEnemyAI3 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-enemyai3-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x13a9fL, 0x13e9cL, 0x16f55L, 0x14b16L, 0x37932L,
            0x205daL, 0x20c6fL, 0x1088dL, 0x13565L,
            0x1f183L, 0x12d7bL, 0x1f0dcL, 0x1b6b7L, 0x1db65L, 0x1aa1dL,
        };
        long[] xrefs = { 0x1548eL, 0x13a9fL, 0x13e9cL, 0x16f55L, 0x14b16L,
                         0x205daL, 0x20c6fL, 0x3c43L, 0x3c47L, 0x3c4bL, 0x3af9L,
                         0x1f183L, 0x13488L };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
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
                    w.println("--- listing (first 600 instr) ---");
                    InstructionIterator it = listing.getInstructions(f.getBody(), true);
                    int n = 0;
                    while (it.hasNext() && n < 600) {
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
