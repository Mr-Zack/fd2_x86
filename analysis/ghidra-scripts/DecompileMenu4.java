import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.util.task.ConsoleTaskMonitor;
import java.io.*;

public class DecompileMenu4 extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] addrs = {
            "0002f7b6", // damage calc (called from 0x2ebe1)
            "0002f631", // damage application A
            "0002f4d4", // damage application B
            "0004ebe3", // random (%100<3 double attack)
            "000179d5", // p2 box drawing
            "0004e751", // pathfinding part 1
            "0004e5cc", // pathfinding part 2
            "00012d7b", // unit cycling
            "0001b932", // item list display (already have, re-include)
            "0002facd"  // battle scene setup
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
                if (res != null && res.getDecompiledFunction() != null) {
                    sb.append(res.getDecompiledFunction().getC());
                } else {
                    sb.append("DECOMPILE FAILED\n");
                }
                sb.append("\n\n");
            } catch (Exception e) {
                sb.append("########## target 0x").append(a).append(" ERROR ").append(e).append(" ##########\n\n");
            }
        }
        decomp.dispose();
        FileWriter w = new FileWriter("/home/hatch/workspace/fd2_x86/analysis/decompile-menu4-2026-12-03.txt");
        w.write(sb.toString());
        w.close();
        println("WROTE decompile-menu4");
    }
    private ghidra.program.model.address.Address addr(String s) {
        return currentProgram.getAddressFactory().getAddress("0x" + s);
    }
}
