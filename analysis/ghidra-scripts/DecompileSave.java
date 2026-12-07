import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.util.task.ConsoleTaskMonitor;
import java.io.*;

public class DecompileSave extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] addrs = {
            "00019df7", // strongest save candidate (3x FD2.SAV, malloc 0x59cb, slots)
            "00010010", // init: FD2.SAV + FD2.TMP refs
            "00020c6f", // SAV pusher
            "00025ebb", // SAV pusher
            "0002968d", // SAV pusher x2
            "0002986f", // SAV pusher
            "0002ac7d", // SAV pusher
            "0002d80d", // SAV pusher
            "0001f894", // SAV pusher
            "0004df28", // XOR stream crypt (36 bytes)
            "000168b6"  // giant map fn, caller of 19df7 at 0x16fed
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
        FileWriter w = new FileWriter("/home/hatch/workspace/fd2_x86/analysis/decompile-save-2026-12-03.txt");
        w.write(sb.toString());
        w.close();
        println("WROTE decompile-save");
    }
    private ghidra.program.model.address.Address addr(String s) {
        return currentProgram.getAddressFactory().getAddress("0x" + s);
    }
}
