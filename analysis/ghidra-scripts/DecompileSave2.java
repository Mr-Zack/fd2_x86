import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.util.task.ConsoleTaskMonitor;
import java.io.*;

public class DecompileSave2 extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] addrs = {
            "00016f55", // caller of 19df7 (p2 menu dispatch; which menu?)
            "00026152", // post-title-LOAD; also calls 2968d
            "00029300", // calls both 2968d (save slot) and 2986f (load menu)
            "00029bcb", // slot list UI
            "0001f882", // generic loader called after SAV decrypt
            "0004e809", // chapter loader (called with 0x3c03)
            "00011019", // icon lookup (unit byte7, FDICON file)
            "0001b83d", // weapon slot find
            "0001b722", // weapon id
            "0001b8a6", // item count
            "0004e8bc", // weapon record id*0x17+0x2ad
            "00019953", // confirm dialog (returns 1 if yes)
            "00026996", // redraw after slot UI
            "0001b1e7"  // 19df7 action 0 (war report?)
        };
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        StringBuilder sb = new StringBuilder();
        for (String a : addrs) {
            try {
                Function f = getFunctionAt(addr(a));
                if (f == null) { sb.append("########## target 0x").append(a).append(" NOT FOUND ##########\n\n"); continue; }
                sb.append("########## target 0x").append(a).append(" function=").append(f.getName())
                  .append(" body=[[").append(f.getBody().getMinAddress()).append(", ").append(f.getBody().getMaxAddress()).append("]] ##########\n");
                DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
                if (res != null && res.getDecompiledFunction() != null) sb.append(res.getDecompiledFunction().getC());
                else sb.append("DECOMPILE FAILED\n");
                sb.append("\n\n");
            } catch (Exception e) {
                sb.append("########## target 0x").append(a).append(" ERROR ").append(e).append(" ##########\n\n");
            }
        }
        decomp.dispose();
        FileWriter w = new FileWriter("/home/hatch/workspace/fd2_x86/analysis/decompile-save2-2026-12-03.txt");
        w.write(sb.toString()); w.close();
        println("WROTE decompile-save2");
    }
    private ghidra.program.model.address.Address addr(String s) {
        return currentProgram.getAddressFactory().getAddress("0x" + s);
    }
}
