import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.util.task.ConsoleTaskMonitor;
import java.io.*;

public class DecompileAudio extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] addrs = {
            "00025977", // game music loader (refs FDMUS.DAT)
            "000413c0", // DIG.INI wrapper
            "00044240", // MDI.INI wrapper
            "00025a96", // next to music loader
            "00025b45",
            "00025bf4"  // main candidate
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
        FileWriter w = new FileWriter("/home/hatch/workspace/fd2_x86/analysis/decompile-audio-2026-12-03.txt");
        w.write(sb.toString());
        w.close();
        println("WROTE decompile-audio");
    }
    private ghidra.program.model.address.Address addr(String s) {
        return getAddressFactory().getDefaultAddressSpace().getAddress(Long.parseLong(s, 16));
    }
}
