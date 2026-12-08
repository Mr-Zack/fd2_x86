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

// T9 round 4: FUN_000168b6 (suspected scene/cutscene playback, calls palette
// cycler 7x) plus its callees/helpers, to find the night-walk/turn driver.
public class DecompileT9d extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t9d-2026-12-08.txt";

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
            0x168b6L, // suspected scene playback
            0x1685cL, // called from FUN_00016c57 (sprite scroll)
            0x15e9eL, // map tile fetch (called in sprite setup)
            0x15e71L, // sprite blit helper
            0x4e22aL, // sprite draw (story scene)
            0x4e29cL, // sprite draw (party screen)
            0x4ebffL, // blit helper
            0x4e31cL, // palette cycler (called in map loop)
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
