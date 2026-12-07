import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;

// T8 round 7: attack applier (2ebe1), status applier (22721), status
// writer (1ecc7), status-clear (1b750), attack action (14121),
// AI helper (14ef0), p2 menu (18d8c), herb heal (20c6f),
// AI death callers (15311, 1548e).
public class DecompileT8g extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t8g-2026-12-05.txt";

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
        FunctionManager fm = currentProgram.getFunctionManager();
        long[] targets = {
            0x2ebe1L, 0x22721L, 0x1ecc7L, 0x1b750L, 0x14121L,
            0x14ef0L, 0x18d8cL, 0x20c6fL, 0x15311L, 0x1548eL,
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
                println("DecompileT8g: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileT8g: ALL DONE");
    }
}
