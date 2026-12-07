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

// F7 unblock round 2 (static only): decompile cursor/pathfill helpers
// that the menu/save rounds did not cover:
//   0x12cea = cursor restore (called with entry cursor before 0x18d8c)
//   0x13488 = walk animation after p1 pathfind
//   0x149f8 = 0x14818-adjacent helper (target-list post step)
//   0x4e42c = BFS flood fill behind 0x4e390 / 0x14818
//   0x4e5cc = DFS pathfind behind 0x4e4f6, 0x4e751 = shortest-path record
//   0x145cd, 0x146d1 = small helpers called around p1 entry
//   0x115b6 = target chooser entry (inside giant FUN_000168b6)
//   0x168b6 = giant map key/target function (decompile may be partial)
// Writes to ~/workspace/fd2_x86/analysis/decompile-f7b-2026-12-03.txt
public class DecompileF7b extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-f7b-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x12ceaL,
            0x13488L,
            0x149f8L,
            0x4e42cL,
            0x4e5ccL,
            0x4e751L,
            0x145cdL,
            0x146d1L,
            0x115b6L,
            0x168b6L,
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
                println("DecompileF7b: done 0x" + Long.toHexString(t));
            }
        }
        println("DecompileF7b: done");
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
