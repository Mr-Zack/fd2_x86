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

// F7 enemy-AI round 7 (2026-12-03): spell damage applier 1c75e (called by 2ff01 between two HP reads), plus 2facd.
// 134e4, mark-acted 13512, tile refresh 13a44, select 12d7b, random float
// 37af4, spell damage 2ff01, mage helper 15da2, move override 1f183.
// Writes to ~/workspace/fd2_x86/analysis/decompile-enemyai7-2026-12-03.txt
public class DecompileEnemyAI7 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-enemyai7-2026-12-03.txt";

    @Override
    public void run() throws Exception {
        long[] targets = {
            0x1c75eL, 0x2facdL,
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
                    w.println("--- listing (first 400 instr) ---");
                    InstructionIterator it = listing.getInstructions(f.getBody(), true);
                    int n = 0;
                    while (it.hasNext() && n < 400) {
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
