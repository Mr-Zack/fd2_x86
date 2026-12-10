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

// T17 round 2 (2026-12-08): FULL listings + decompiles for the range-blob
// highlight draw (4e016), normal tile draw (4e22a), status-window
// open/draw (17e0b, 18409), map redraw (16c57, 11cac), water/anim
// helpers (4eee0, 24d22), unit sprite draw (127e0), walk path
// (4e680), walk anim (4e751), post-walk (13488), cursor restore
// (12cea), menu erase (176b4), box draw (11eb0).
// Writes to ~/workspace/fd2_x86/analysis/decompile-t17b-2026-12-08.txt
public class DecompileT17b extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t17b-2026-12-08.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x4e016L, 0x4e22aL, 0x17e0bL, 0x18409L, 0x16c57L, 0x11cacL,
            0x4eee0L, 0x24d22L, 0x127e0L, 0x4e680L, 0x4e751L, 0x13488L,
            0x12ceaL, 0x176b4L, 0x11eb0L, 0x4e390L,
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
                println("DecompileT17b: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileT17b: done");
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
