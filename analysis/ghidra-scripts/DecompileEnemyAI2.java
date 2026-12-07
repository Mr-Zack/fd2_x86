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

// F7 enemy-AI round 2 (2026-12-03): 3ecc-writer fn ~0x205b4 + helper 0x205be,
// prime AI candidates 14b78/14121/1bbdc/1cff0, event driver 2af28,
// 3ecc readers 1a30b/11eee, scene loader 10010.
// Writes to ~/workspace/fd2_x86/analysis/decompile-enemyai2-2026-12-03.txt
public class DecompileEnemyAI2 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-enemyai2-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x205b4L, 0x205beL, 0x20421L, 0x203bdL,
            0x14b78L, 0x14121L, 0x1bbdcL, 0x1cff0L,
            0x2af28L, 0x1a30bL, 0x11eeeL, 0x10010L,
            0x14237L, 0x15055L, 0x15311L, 0x1567eL, 0x1598aL, 0x1548eL,
        };
        long[] xrefs = { 0x14b78L, 0x14121L, 0x1bbdcL, 0x1cff0L, 0x2af28L,
                         0x205b4L, 0x205beL, 0x20421L, 0x203bdL, 0x1a30bL, 0x11eeeL };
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
