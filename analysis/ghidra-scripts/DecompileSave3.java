import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.util.task.ConsoleTaskMonitor;
import java.io.*;

public class DecompileSave3 extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] addrs = {
            "00015f84", // text display (2nd arg = text id 0x19a etc.)
            "0001b932", // equipment/item list screen (slot enumeration)
            "00029620", // 29300 action 0
            "0001728c", // 16f55 action 2
            "0001a30b", // 16f55 action 3 end (end turn?)
            "0002af28", // deploy loop in 26152
            "0002670e", // deploy UI, calls 29300 system menu
            "00026ce4", // 29300 menu draw
            "00026e38", // 29300 key read
            "00029ab2"  // slot UI draw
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
        FileWriter w = new FileWriter("/home/hatch/workspace/fd2_x86/analysis/decompile-save3-2026-12-03.txt");
        w.write(sb.toString()); w.close();
        println("WROTE decompile-save3");
    }
    private ghidra.program.model.address.Address addr(String s) {
        return currentProgram.getAddressFactory().getAddress("0x" + s);
    }
}
