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

// Decompile the F7-unblock menu/battle functions.
// Writes to ~/workspace/fd2_x86/analysis/decompile-menu-2026-12-03.txt
public class DecompileMenu extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-menu-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x18890L, // unit action menu handler
            0x18d8cL, // target/destination chooser (mode 0/1)
            0x18b84L, // movement range computation
            0x1bbdcL, // 0x115b6 caller (mode 6/3)
            0x1cff0L, // 0x115b6 caller (mode 6)
            0x13488L, // called after action chosen (inside giant fn; may fail)
            0x134e4L,
            0x14742L,
            0x25a96L, // called after cursor moves in mode 4
            0x1f183L, // unit test used for icon choice
            0x12d7bL, // unit status (Esc cycle)
            0x16f55L, // called when no unit at cursor
            0x17aedL, // called for some units on Return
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
                w.println("--- first 40 instructions ---");
                while (iit.hasNext() && n < 40) {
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
                println("DecompileMenu: done 0x" + Long.toHexString(t));
            }
            // xrefs to the submenu handler and the chooser
            w.println("########## xrefs ##########");
            for (long t : new long[]{0x18890L, 0x18d8cL, 0x115b6L, 0x11aa8L, 0x10620L}) {
                Address a = toAddr(t);
                w.println("=== xrefs to 0x" + Long.toHexString(t) + " ===");
                for (ghidra.program.model.symbol.Reference r : currentProgram.getReferenceManager().getReferencesTo(a)) {
                    w.println("  from " + r.getFromAddress() + " type=" + r.getReferenceType());
                }
            }
        }
        println("DecompileMenu: done");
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
