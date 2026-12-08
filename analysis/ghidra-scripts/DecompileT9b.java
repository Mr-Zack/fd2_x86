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

// T9 round 2:
//  - decompile FUN_000265ec (redraw in story-scene loop; phase -> icon?)
//  - decompile FUN_0002670e (dialogue advance), FUN_00015f84 (map/field draw),
//    FUN_00010620 (input poll), FUN_00017aa9 (delay), FUN_0001f525,
//    FUN_00018890 (map step), FUN_00013565
//  - xrefs to phase _DAT_00003f52 (0x3f52) and tick _DAT_0000046c (0x46c)
public class DecompileT9b extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t9b-2026-12-08.txt";

    private String decompileOne(Function f) throws Exception {
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
        String s = res.getDecompiledFunction() == null ? null : res.getDecompiledFunction().getC();
        decomp.dispose();
        return s;
    }

    private void dumpXrefs(PrintWriter out, long addr, String label, int cap) {
        out.println("########## xrefs to " + label + " (0x" + Long.toHexString(addr) + ") ##########");
        Address a = toAddr(addr);
        ReferenceIterator ri = currentProgram.getReferenceManager().getReferencesTo(a);
        FunctionManager fm = currentProgram.getFunctionManager();
        int n = 0;
        while (ri.hasNext() && n < cap) {
            Reference r = ri.next();
            Function f = fm.getFunctionContaining(r.getFromAddress());
            out.println("  " + r.getFromAddress() + " type=" + r.getReferenceType() +
                        " func=" + (f == null ? "?" : f.getName()));
            n++;
        }
        out.println("total (capped at " + cap + "): " + n);
        out.println();
    }

    @Override
    public void run() throws Exception {
        PrintWriter out = new PrintWriter(new FileWriter(OUT));
        long[] targets = {
            0x265ecL, // redraw in story-scene loop
            0x2670eL, // dialogue advance (writes unit table ptr)
            0x15f84L, // map/field draw (large)
            0x10620L, // input poll
            0x17aa9L, // delay helper
            0x1f525L, // called after image load in story scene
            0x18890L, // map step (FUN_00018890)
            0x13565L, // map post-step
            0x1f894L, // scene-state query (reads/writes unit table ptr)
            0x1f882L, // scene init helper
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
        dumpXrefs(out, 0x3f52L, "_DAT_00003f52 phase", 120);
        dumpXrefs(out, 0x46cL, "_DAT_0000046c tick", 120);
        out.close();
    }
}
