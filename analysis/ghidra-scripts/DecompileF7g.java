import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.app.script.GhidraScript;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;

// F7 static-2 round (2026-12-03), part G: FUN_000146a7 (neighbour flag
// setter used by 14625), FUN_000111ba (DAT entry loader: filename ptr,
// old-ptr slot, entry index), FUN_0004df4c (range-buffer reset),
// FUN_0004e71f / FUN_0004e703 (path DFS helpers).
// Writes to ~/workspace/fd2_x86/analysis/decompile-f7g-2026-12-03.txt
public class DecompileF7g extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-f7g-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = { 0x146a7L, 0x111baL, 0x4df4cL, 0x4e71fL, 0x4e703L };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            Listing listing = currentProgram.getListing();
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                if (f != null) {
                    InstructionIterator iit = listing.getInstructions(f.getBody(), true);
                    int n = 0;
                    w.println("--- FULL listing (" + f.getName() + ") ---");
                    while (iit.hasNext()) {
                        Instruction ins = iit.next();
                        w.println(ins.getAddress() + "  " + ins.toString());
                        n++;
                    }
                    w.println("--- instruction count: " + n + " ---");
                    w.println("--- decompile ---");
                    String c = decompileOne(f);
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                }
                w.println();
                w.flush();
                println("DecompileF7g: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileF7g: done");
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
