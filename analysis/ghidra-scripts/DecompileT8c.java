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

// T8 round 3: selection gate (12c0d), redraw (4e381), move/attack (4e4f6),
// post-action (13488/134e4/13a44/12cea), enemy phase (1d80b/1d8ba),
// END action (14b78), damage candidates (1366a/13a9f/13e9c/14121/14237/1d51d),
// vanished check (34894), icon test (1f183), redraw helper (11cac).
public class DecompileT8c extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t8c-2026-12-05.txt";

    private String decompileOne(Function f) throws Exception {
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
        String s = res.getDecompiledFunction() == null ? null : res.getDecompiledFunction().getC();
        decomp.dispose();
        return s;
    }

    private void dumpCalls(PrintWriter w, FunctionManager fm, Listing listing, long t) {
        Function f = fm.getFunctionAt(toAddr(t));
        w.println("--- CALLs inside 0x" + Long.toHexString(t) + " ---");
        if (f == null) { w.println("NONE"); return; }
        InstructionIterator it = listing.getInstructions(f.getBody(), true);
        Set<String> seen = new HashSet<String>();
        while (it.hasNext()) {
            Instruction ins = it.next();
            String s = ins.toString();
            if (s.contains("CALL") && seen.add(s)) {
                w.println(ins.getAddress() + "  " + s);
            }
        }
    }

    private void dumpXrefsTo(PrintWriter w, FunctionManager fm, long t) {
        w.println("--- xrefs to 0x" + Long.toHexString(t) + " ---");
        ReferenceIterator ri = currentProgram.getReferenceManager().getReferencesTo(toAddr(t));
        int n = 0;
        while (ri.hasNext() && n < 60) {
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
        Listing listing = currentProgram.getListing();
        long[] targets = {
            0x12c0dL, 0x4e381L, 0x11cacL, 0x4e4f6L, 0x13488L, 0x134e4L,
            0x13a44L, 0x12ceaL, 0x1d80bL, 0x1d8baL, 0x14b78L, 0x1366aL,
            0x13a9fL, 0x13e9cL, 0x14121L, 0x14237L, 0x1d51dL, 0x34894L,
            0x1f183L,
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
                println("DecompileT8c: done 0x" + Long.toHexString(t));
            }
            dumpCalls(w, fm, listing, 0x4e381L);
            w.println();
            dumpCalls(w, fm, listing, 0x12c0dL);
            w.println();
            dumpCalls(w, fm, listing, 0x4e4f6L);
            w.println();
            dumpXrefsTo(w, fm, 0x12c0dL);
            w.println();
            dumpXrefsTo(w, fm, 0x4e381L);
            w.println();
            dumpXrefsTo(w, fm, 0x13a44L);
            w.flush();
        }
        println("DecompileT8c: ALL DONE");
    }
}
