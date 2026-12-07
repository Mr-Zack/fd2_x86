import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.HashSet;
import java.util.Set;

// T8 unselectable investigation, round 1:
//  - decompile the map input pump (117e7) + attack execution (18890) + turn helpers
//  - dump CALL targets inside 117e7 (to find draw + Return handler)
//  - dump all xrefs to the unit-table pointer _DAT_00003a45 (addr 0x3a45)
//  - dump the full code listing for offline grep
public class DecompileT8 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t8-2026-12-05.txt";
    private static final String LISTING_OUT = "/home/hatch/workspace/fd2_x86/analysis/listing-t8-2026-12-05.txt";

    private String decompileOne(Function f) throws Exception {
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
        String s = res.getDecompiledFunction() == null ? null : res.getDecompiledFunction().getC();
        decomp.dispose();
        return s;
    }

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x117e7L, // map-state input pump (player phase + enemy phase driver)
            0x18890L, // p1 action execution
            0x13512L, // mark unit acted
            0x13536L, // clear acted flags (new turn)
            0x1a30bL, // turn switch
            0x115b6L, // target selection
            0x16f55L, // called when no unit at cursor
            0x17aedL, // called for some units on Return
            0x12d7bL, // unit status (Esc cycle)
        };
        FunctionManager fm = currentProgram.getFunctionManager();
        Listing listing = currentProgram.getListing();
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = fm.getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                if (f != null) {
                    w.println("--- decompile ---");
                    String c = decompileOne(f);
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                }
                w.println();
                w.flush();
                println("DecompileT8: done 0x" + Long.toHexString(t));
            }
            // CALL targets inside 117e7
            w.println("########## CALL targets inside FUN_000117e7 ##########");
            Function f117e7 = fm.getFunctionAt(toAddr(0x117e7L));
            if (f117e7 != null) {
                InstructionIterator it = listing.getInstructions(f117e7.getBody(), true);
                Set<String> seen = new HashSet<String>();
                while (it.hasNext()) {
                    Instruction ins = it.next();
                    String s = ins.toString();
                    if (s.contains("CALL")) {
                        if (seen.add(s)) {
                            w.println(ins.getAddress() + "  " + s);
                        }
                    }
                }
            }
            w.println();
            // xrefs to _DAT_00003a45 (unit table pointer)
            w.println("########## xrefs to _DAT_00003a45 (unit table ptr) ##########");
            Address u = toAddr(0x3a45L);
            ReferenceIterator ri = currentProgram.getReferenceManager().getReferencesTo(u);
            int n = 0;
            while (ri.hasNext() && n < 400) {
                Reference r = ri.next();
                Function cf = fm.getFunctionContaining(r.getFromAddress());
                w.println(r.getFromAddress() + " in " + (cf == null ? "?" : cf.getName()) +
                        " type=" + r.getReferenceType());
                n++;
            }
            w.println("total xrefs to 0x3a45: " + n);
            w.flush();
        }
        // Full code listing dump for offline grep
        try (PrintWriter w = new PrintWriter(new FileWriter(LISTING_OUT))) {
            Address start = toAddr(0x10000L);
            Address end = toAddr(0x38000L);
            InstructionIterator it = listing.getInstructions(start, true);
            int n = 0;
            while (it.hasNext()) {
                Instruction ins = it.next();
                if (ins.getAddress().getOffset() > 0x38000L) break;
                w.println(ins.getAddress() + "  " + ins.toString());
                n++;
            }
            w.println("; total instructions: " + n);
        }
        println("DecompileT8: ALL DONE");
    }
}
