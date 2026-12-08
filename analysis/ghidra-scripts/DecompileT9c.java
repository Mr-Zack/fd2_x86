import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.Reference;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;

// T9 round 3: FUN_00026eda (phase advance, tick-driven) and
// FUN_00027079 (reads phase 5x) — the field/cutscene animator core.
// Also FUN_00016c57 (reads tick; sprite timing?), FUN_000165ac
// (sprite setup), FUN_00016b43 (sprite finalize), FUN_000164e8.
public class DecompileT9c extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t9c-2026-12-08.txt";

    private String decompileOne(Function f) throws Exception {
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
        String s = res.getDecompiledFunction() == null ? null : res.getDecompiledFunction().getC();
        decomp.dispose();
        return s;
    }

    @Override
    public void run() throws Exception {
        PrintWriter out = new PrintWriter(new FileWriter(OUT));
        long[] targets = {
            0x26edaL, // phase advance (tick-driven)
            0x27079L, // reads phase 5x
            0x16c57L, // reads tick; sprite timing?
            0x165acL, // sprite setup (x,y,mode)
            0x16b43L, // sprite finalize
            0x164e8L, // called in map draw loop
            0x16559L, // sprite clear?
            0x16e24L, // map-row helper
        };
        FunctionManager fm = currentProgram.getFunctionManager();
        Listing listing = currentProgram.getListing();
        for (long t : targets) {
            Address a = toAddr(t);
            Function f = fm.getFunctionAt(a);
            out.println("########## target 0x" + Long.toHexString(t) +
                        " function=" + (f == null ? "NONE" : f.getName() +
                        " body=" + f.getBody()) + " ##########");
            if (f != null) {
                String s = decompileOne(f);
                out.println("--- decompile ---");
                out.println(s == null ? "(decompile failed)" : s);
                out.println("--- CALL targets inside ---");
                InstructionIterator it = listing.getInstructions(f.getBody(), true);
                while (it.hasNext()) {
                    Instruction ins = it.next();
                    if (ins.getMnemonicString().equals("CALL")) {
                        for (Reference r : ins.getReferencesFrom()) {
                            out.println("  " + ins.getAddress() + " -> " + r.getToAddress());
                        }
                    }
                }
            }
            out.println();
        }
        out.close();
    }
}
