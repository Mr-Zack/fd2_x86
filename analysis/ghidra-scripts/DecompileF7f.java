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

// F7 static-2 round (2026-12-03), part F: the function containing 0x10209
// (sole writer of _DAT_00003a69 terrain-table pointer and _DAT_00003a51
// range-buffer pointer), FUN_0004e680 (path DFS step test), FUN_00014625
// (cell flag setter used by 145cd), FUN_00012c0d, FUN_00034894 (full).
// Writes to ~/workspace/fd2_x86/analysis/decompile-f7f-2026-12-03.txt
public class DecompileF7f extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-f7f-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            Listing listing = currentProgram.getListing();
            Address a10209 = toAddr(0x10209L);
            Function fInit = currentProgram.getFunctionManager().getFunctionContaining(a10209);
            w.println("===== function containing 0x10209: " +
                    (fInit == null ? "NONE" : fInit.getName() + " @ " + fInit.getEntryPoint() + " body=" + fInit.getBody()));
            w.println();
            long[] targets = {
                0x4e680L, 0x14625L, 0x12c0dL, 0x34894L, 0x13488L, 0x12ceaL,
            };
            if (fInit != null) {
                dumpFunc(w, listing, fInit);
            }
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                if (f != null) {
                    dumpFunc(w, listing, f);
                } else {
                    InstructionIterator iit = listing.getInstructions(a, true);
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
                println("DecompileF7f: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileF7f: done");
    }

    private void dumpFunc(PrintWriter w, Listing listing, Function f) throws Exception {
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
        w.println();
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
