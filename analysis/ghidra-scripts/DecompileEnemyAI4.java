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

// F7 enemy-AI round 4 (2026-12-03): phase driver 1d8ba/1d80b, attack-in-place
// 14ef0, fallback 13e9c, standby 13fd4, mage helpers 1598a/15311, counter
// check 1debe, unit lookup 12c60, script move 15df3.
// Writes to ~/workspace/fd2_x86/analysis/decompile-enemyai4-2026-12-03.txt
public class DecompileEnemyAI4 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-enemyai4-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x1d8baL, 0x1d80bL, 0x14ef0L, 0x13e9cL, 0x13fd4L,
            0x1598aL, 0x15311L, 0x1debeL, 0x12c60L, 0x15df3L,
            0x1bb8cL, 0x32975L, 0x12263L, 0x1f04aL,
        };
        long[] xrefs = { 0x14ef0L, 0x13e9cL, 0x13fd4L, 0x1598aL, 0x15311L,
                         0x1debeL, 0x12c60L, 0x1d80bL, 0x1d8baL };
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
