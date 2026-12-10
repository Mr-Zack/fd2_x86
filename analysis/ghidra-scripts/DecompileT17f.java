import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.app.script.GhidraScript;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.Set;

// T17-fix round (2026-12-09): decompile FUN_0002000a (called by the
// F1 / PgUp key handlers in battle, per T17-REA §7.2) plus every
// function it calls directly (one level), plus the list of callers.
// Writes to ~/workspace/fd2_x86/analysis/decompile-t17f-2000a-2026-12-09.txt
public class DecompileT17f extends GhidraScript {
    private static final String OUT =
        "/home/hatch/workspace/fd2_x86/analysis/decompile-t17f-2000a-2026-12-09.txt";

    @Override
    public void run() throws Exception {
        long target = 0x2000aL;
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            Address a = toAddr(target);
            FunctionManager fm = currentProgram.getFunctionManager();
            Function f = fm.getFunctionAt(a);
            if (f == null) {
                f = fm.getFunctionContaining(a);
            }
            w.println("########## target 0x" + Long.toHexString(target) +
                    " function=" +
                    (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) +
                    " ##########");
            // Callers (xrefs to the target address).
            w.println("--- callers / references TO 0x2000a ---");
            ReferenceIterator rit =
                currentProgram.getReferenceManager().getReferencesTo(a);
            int rc = 0;
            while (rit.hasNext()) {
                Reference r = rit.next();
                w.println(r.getFromAddress() + "  " + r.getReferenceType() +
                        "  in function=" +
                        fm.getFunctionContaining(r.getFromAddress()));
                rc++;
            }
            w.println("--- caller count: " + rc + " ---");
            w.println();

            Listing listing = currentProgram.getListing();
            Set<Long> callees = new LinkedHashSet<Long>();
            if (f != null) {
                InstructionIterator iit = listing.getInstructions(f.getBody(), true);
                int n = 0;
                w.println("--- FULL listing (" + f.getName() + ") ---");
                while (iit.hasNext()) {
                    Instruction ins = iit.next();
                    w.println(ins.getAddress() + "  " + ins.toString());
                    n++;
                    // Collect direct CALL targets.
                    if (ins.getFlowType().isCall()) {
                        for (Address dst : ins.getDefaultFlows()) {
                            long t = dst.getOffset();
                            if (t != target) callees.add(t);
                        }
                    }
                }
                w.println("--- instruction count: " + n + " ---");
                w.println("--- decompile ---");
                String c = decompileOne(f);
                w.println(c == null ? "DECOMPILE_FAILED" : c);
            } else {
                InstructionIterator iit = listing.getInstructions(a, true);
                int n = 0;
                w.println("--- first 200 instructions (no function) ---");
                while (iit.hasNext() && n < 200) {
                    Instruction ins = iit.next();
                    w.println(ins.getAddress() + "  " + ins.toString());
                    n++;
                }
            }
            w.println();
            w.println("########## callees of 0x2000a (" + callees.size() + ") ##########");
            for (Long ct : callees) {
                Address ca = toAddr(ct);
                Function cf = fm.getFunctionAt(ca);
                if (cf == null) cf = fm.getFunctionContaining(ca);
                w.println("########## callee 0x" + Long.toHexString(ct) +
                        " function=" +
                        (cf == null ? "NONE" : cf.getName() + " body=" + cf.getBody()) +
                        " ##########");
                if (cf != null) {
                    InstructionIterator iit = listing.getInstructions(cf.getBody(), true);
                    int n = 0;
                    w.println("--- FULL listing (" + cf.getName() + ") ---");
                    while (iit.hasNext()) {
                        Instruction ins = iit.next();
                        w.println(ins.getAddress() + "  " + ins.toString());
                        n++;
                    }
                    w.println("--- instruction count: " + n + " ---");
                    w.println("--- decompile ---");
                    String c = decompileOne(cf);
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                } else {
                    InstructionIterator iit = listing.getInstructions(ca, true);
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
                println("DecompileT17f: done callee 0x" + Long.toHexString(ct));
            }
        }
        println("DecompileT17f: done");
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
