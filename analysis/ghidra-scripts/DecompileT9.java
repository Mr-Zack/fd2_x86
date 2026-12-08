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
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;

// T9 hero-turn investigation:
//  - decompile the main event/state handlers (25ebb, 26152, 22e5c)
//    and the map pump (117e7) to find the cutscene/turn driver
//  - dump CALL targets inside each, and xrefs to the unit-table
//    pointer _DAT_00003a45 plus the tick/phase globals
public class DecompileT9 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t9-2026-12-08.txt";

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
            0x25ebbL, // event/state handler (reads/writes _DAT_00003c03)
            0x26152L, // post-dispatch handler (1178 bytes)
            0x22e5cL, // called when _DAT_00003ecc==1
            0x117e7L, // map-state input pump
            0x25977L, // music/sequence driver (called in main loop)
            0x1f1ccL, // referenced from map pump (unit helper?)
            0x1f30aL, // referenced from map pump (unit helper?)
            0x12ceaL, // called with unit x,y (FUN_00012d7b)
            0x12c60L, // unit-table accessor
            0x12c0dL, // unit-table accessor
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
        // xrefs to unit-table pointer 0x3a45
        out.println("########## xrefs to _DAT_00003a45 (unit table ptr) ##########");
        Address tbl = toAddr(0x3a45L);
        ReferenceIterator ri = currentProgram.getReferenceManager().getReferencesTo(tbl);
        int n = 0;
        while (ri.hasNext() && n < 200) {
            Reference r = ri.next();
            Function f = fm.getFunctionContaining(r.getFromAddress());
            out.println("  " + r.getFromAddress() + " type=" + r.getReferenceType() +
                        " func=" + (f == null ? "?" : f.getName()));
            n++;
        }
        out.println("total xrefs to 0x3a45 (capped at 200): " + n);
        out.close();
    }
}
