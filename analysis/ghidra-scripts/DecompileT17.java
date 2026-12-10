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

// T17 round (2026-12-08): FULL listings + decompiles for the p2 menu
// selection draw (179d5), menu wait/redraw loop (17898), menu box
// draws (17643, 175a9, 176b4), box draw (11eb0), Menu A (16f55),
// status window (17aed), walk pathfind (4e751), tile-flag reset (4df4c).
// Writes to ~/workspace/fd2_x86/analysis/decompile-t17-2026-12-08.txt
public class DecompileT17 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t17-2026-12-08.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x179d5L, 0x17898L, 0x17643L, 0x175a9L, 0x176b4L, 0x11eb0L,
            0x16f55L, 0x17aedL, 0x4e751L, 0x4df4cL, 0x11aa8L, 0x13488L,
        };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                Listing listing = currentProgram.getListing();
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
                println("DecompileT17: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileT17: done");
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
