import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;

// F7 unblock round 2 (static only), part C: the map key handler that calls
// FUN_00018890 (at 0x11943), the key reader FUN_00012dac, and the unit
// validity check FUN_00034894. Settles what tile the cursor is on when
// 0x18890 starts (local_14/local_18 = entry cursor).
// Writes to ~/workspace/fd2_x86/analysis/decompile-f7c-2026-12-03.txt
public class DecompileF7c extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-f7c-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x117e7L,
            0x11943L,
            0x12dacL,
            0x34894L,
            0x11aa8L,
        };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                Listing listing = currentProgram.getListing();
                InstructionIterator iit = listing.getInstructions(a, true);
                int n = 0;
                w.println("--- first 60 instructions ---");
                while (iit.hasNext() && n < 60) {
                    Instruction ins = iit.next();
                    w.println(ins.getAddress() + "  " + ins.toString());
                    n++;
                }
                if (f != null) {
                    w.println("--- decompile ---");
                    String c = decompileOne(f);
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                }
                w.println();
                w.flush();
                println("DecompileF7c: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileF7c: done");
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
