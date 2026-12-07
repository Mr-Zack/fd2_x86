import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.HashSet;
import java.util.Set;

// T8 round 4: draw path (122dc/127a9/1acf3/127e0/129ec/1297d/11eee),
// attack/damage (14818/1debe/13fd4), movement-script dispatch
// (12eaa/1300d/13185/13315), helpers (4e8a5/146d1/145cd/4e390/4df4c).
public class DecompileT8d extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t8d-2026-12-05.txt";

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

    @Override
    public void run() throws Exception {
        FunctionManager fm = currentProgram.getFunctionManager();
        Listing listing = currentProgram.getListing();
        long[] targets = {
            0x122dcL, 0x127a9L, 0x1acf3L, 0x127e0L, 0x129ecL, 0x1297dL,
            0x11eeeL, 0x14818L, 0x1debeL, 0x13fd4L, 0x12eaaL, 0x1300dL,
            0x13185L, 0x13315L, 0x4e8a5L, 0x146d1L, 0x145cdL, 0x4e390L,
            0x4df4cL,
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
                println("DecompileT8d: done 0x" + Long.toHexString(t));
            }
            dumpCalls(w, fm, listing, 0x122dcL);
            w.println();
            dumpCalls(w, fm, listing, 0x127a9L);
            w.println();
            dumpCalls(w, fm, listing, 0x1acf3L);
            w.println();
            dumpCalls(w, fm, listing, 0x14818L);
            w.flush();
        }
        println("DecompileT8d: ALL DONE");
    }
}
