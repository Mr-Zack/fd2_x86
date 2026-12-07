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

// F7 enemy-AI round 5 (2026-12-03): target counting 14818, reachable-tile
// enumerator 14b16, counter check 1debe, spell/item scorers 15b77/15880,
// flag markers 145cd/146d1, area counter 149f8, spell/item attacks
// 15311/15055, item/spell listers 1b8a6/1c269, spell record 4e866.
// Writes to ~/workspace/fd2_x86/analysis/decompile-enemyai5-2026-12-03.txt
public class DecompileEnemyAI5 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-enemyai5-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x14818L, 0x14b16L, 0x1debeL, 0x15b77L, 0x15880L,
            0x145cdL, 0x146d1L, 0x149f8L, 0x15311L, 0x15055L,
            0x1b8a6L, 0x1c269L, 0x4e866L, 0x37932L,
        };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            DecompInterface decomp = new DecompInterface();
            decomp.openProgram(currentProgram);
            Listing listing = currentProgram.getListing();
            for (long t : targets) {
                w.println("########## target 0x" + Long.toHexString(t) + " ##########");
                try {
                    Address a = toAddr(t);
                    Function f = listing.getFunctionContaining(a);
                    if (f == null) {
                        w.println("NO FUNCTION at 0x" + Long.toHexString(t));
                        continue;
                    }
                    w.println("function=" + f.getName() + " body=" + f.getBody());
                    w.println("--- listing (first 600 instr) ---");
                    InstructionIterator it = listing.getInstructions(f.getBody(), true);
                    int n = 0;
                    while (it.hasNext() && n < 600) {
                        Instruction ins = it.next();
                        w.println(ins.getAddress() + "  " + ins.toString());
                        n++;
                    }
                    w.println("--- decompile ---");
                    DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
                    if (res != null && res.getDecompiledFunction() != null) {
                        w.println(res.getDecompiledFunction().getC());
                    } else {
                        w.println("DECOMPILE FAILED: " + (res == null ? "null" : res.getErrorMessage()));
                    }
                } catch (Exception e) {
                    w.println("EXCEPTION: " + e);
                    e.printStackTrace(w);
                }
                w.println();
            }
            decomp.dispose();
        }
    }
}
