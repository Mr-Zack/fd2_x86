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

// T8 round 6: damage calc (2f7b6), counterattack (1f0dc), death anim
// (1db65), leave-on-arrival (32975), input read (12dac), turn-start
// helpers (17aa9/1a813/1a866/25a96/1e292/13565/2000a/11aa8), cursor
// moves (11b48/11b9b/11c59/11bfa). Plus xrefs to 1db65/32975/2f7b6.
public class DecompileT8f extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t8f-2026-12-05.txt";

    private String decompileOne(Function f) throws Exception {
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
        String s = res.getDecompiledFunction() == null ? null : res.getDecompiledFunction().getC();
        decomp.dispose();
        return s;
    }

    private void dumpXrefsTo(PrintWriter w, FunctionManager fm, long t) {
        w.println("--- xrefs to 0x" + Long.toHexString(t) + " ---");
        ReferenceIterator ri = currentProgram.getReferenceManager().getReferencesTo(toAddr(t));
        int n = 0;
        while (ri.hasNext() && n < 40) {
            Reference r = ri.next();
            Function cf = fm.getFunctionContaining(r.getFromAddress());
            w.println(r.getFromAddress() + " in " + (cf == null ? "?" : cf.getName()));
            n++;
        }
        w.println("total: " + n);
    }

    @Override
    public void run() throws Exception {
        FunctionManager fm = currentProgram.getFunctionManager();
        long[] targets = {
            0x2f7b6L, 0x1f0dcL, 0x1db65L, 0x32975L, 0x12dacL, 0x17aa9L,
            0x1a813L, 0x1a866L, 0x25a96L, 0x1e292L, 0x13565L, 0x2000aL,
            0x11aa8L, 0x11b48L, 0x11b9bL, 0x11c59L, 0x11bfaL,
        };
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
                println("DecompileT8f: done 0x" + Long.toHexString(t));
            }
            dumpXrefsTo(w, fm, 0x1db65L);
            w.println();
            dumpXrefsTo(w, fm, 0x32975L);
            w.println();
            dumpXrefsTo(w, fm, 0x2f7b6L);
            w.flush();
        }
        println("DecompileT8f: ALL DONE");
    }
}
