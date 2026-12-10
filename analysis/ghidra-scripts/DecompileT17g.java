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

// T17-fix round (2026-12-09): decompile the p2 item submenu
// FUN_0001bbdc and magic submenu FUN_0001cff0, plus the
// availability checks FUN_0001b8a6 (item) and FUN_0001c269
// (magic). Each target: callers, full listing, decompile, and one
// level of direct callees (deduped across targets).
// Writes to ~/workspace/fd2_x86/analysis/decompile-t17f-itemmagic-2026-12-09.txt
public class DecompileT17g extends GhidraScript {
    private static final String OUT =
        "/home/hatch/workspace/fd2_x86/analysis/decompile-t17f-itemmagic-2026-12-09.txt";
    private static final long[] TARGETS = {0x1bbdcL, 0x1cff0L, 0x1b8a6L, 0x1c269L};

    @Override
    public void run() throws Exception {
        Set<Long> allCallees = new LinkedHashSet<Long>();
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            FunctionManager fm = currentProgram.getFunctionManager();
            Listing listing = currentProgram.getListing();
            for (long target : TARGETS) {
                Address a = toAddr(target);
                Function f = fm.getFunctionAt(a);
                if (f == null) {
                    f = fm.getFunctionContaining(a);
                }
                w.println("########## target 0x" + Long.toHexString(target) +
                        " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) +
                        " ##########");
                w.println("--- callers / references TO 0x" + Long.toHexString(target) + " ---");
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
                if (f != null) {
                    InstructionIterator iit = listing.getInstructions(f.getBody(), true);
                    int n = 0;
                    w.println("--- FULL listing (" + f.getName() + ") ---");
                    while (iit.hasNext()) {
                        Instruction ins = iit.next();
                        w.println(ins.getAddress() + "  " + ins.toString());
                        n++;
                        if (ins.getFlowType().isCall()) {
                            for (Address dst : ins.getDefaultFlows()) {
                                long t = dst.getOffset();
                                if (t != target) allCallees.add(t);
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
                w.flush();
                println("DecompileT17g: done target 0x" + Long.toHexString(target));
            }
            w.println("########## callees (" + allCallees.size() + ", deduped) ##########");
            for (Long ct : allCallees) {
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
                println("DecompileT17g: done callee 0x" + Long.toHexString(ct));
            }
        }
        println("DecompileT17g: done");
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
