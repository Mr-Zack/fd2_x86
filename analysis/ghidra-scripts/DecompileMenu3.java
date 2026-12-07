import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.util.task.ConsoleTaskMonitor;
import java.io.*;

public class DecompileMenu3 extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] addrs = {
            "00017898", // p2 menu display+keywait
            "0001b8a6", // flags[2] setter (item availability)
            "0001c269", // flags[1] setter (magic availability)
            "0002e9a8", // combat animation part 1
            "0002ebe1", // combat damage/animation part 2
            "0001f0dc", // hit check?
            "000111ba", // random/table?
            "00012c0d", // unit at cursor
            "00012eaa", "0001300d", "00013185", "00013315", // path-step actions
            "00013a44", "00013512", "000190ac", "00013fd4", // post-action
            "0002ff01", // magic cast
            "0001d51d", // magic selection loop
            "0001b932", // item list display?
            "0001bffe", // item submenu action?
            "0001bb8c", "0001b8e7", "0001b750" // item transfer/use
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
        FileWriter w = new FileWriter("/home/hatch/workspace/fd2_x86/analysis/decompile-menu3-2026-12-03.txt");
        w.write(sb.toString());
        w.close();
        println("WROTE decompile-menu3");
    }
    private ghidra.program.model.address.Address addr(String s) {
        return currentProgram.getAddressFactory().getAddress("0x" + s);
    }
}
