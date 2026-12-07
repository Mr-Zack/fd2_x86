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

// Round 2: the p2 action menu (0x177fc family), submenu draw/resolve (0x4e390/0x4e4f6),
// and the combat path (0x1f04a/0x2e2b0 + helpers).
// Writes to ~/workspace/fd2_x86/analysis/decompile-menu2-2026-12-03.txt
public class DecompileMenu2 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-menu2-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x177fcL, // p2 action menu loop
            0x173e7L, // menu flags builder 1
            0x1741cL, // menu flags builder 2
            0x176b4L, // menu draw/cleanup
            0x4e390L, // submenu icon draw
            0x4e4f6L, // action-code resolve after tile confirm
            0x4e8a5L, // icon loader
            0x4e8bcL,
            0x1f04aL, // combat prelude?
            0x2e2b0L, // combat resolution?
            0x1b6b7L,
            0x1db65L,
            0x1aa1dL,
            0x1b83dL,
            0x1b722L,
            0x14818L, // tile/action check
            0x1b8a6L,
            0x1c269L,
            0x12c0dL, // unit at cursor
            0x3706eL, // call-through helper
            0x12eaaL, // action byte 0
            0x1300dL, // action byte 1
            0x13185L, // action byte 2
            0x13315L, // action byte else
            0x13a44L,
            0x13512L,
            0x190acL,
            0x13fd4L,
        };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                if (f != null) {
                    w.println("--- decompile ---");
                    String c = decompileOne(f);
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                }
                w.println();
                w.flush();
                println("DecompileMenu2: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileMenu2: done");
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
