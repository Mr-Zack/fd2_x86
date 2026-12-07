import java.io.File;
import java.io.FileWriter;
import java.util.List;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.util.task.ConsoleTaskMonitor;

public class DecompileSave4 extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] targets = {"0x000279bc","0x00029daa","0x000265ec","0x000117e7","0x0001b9de","0x00027d33","0x00026e38","0x00029ab2"};
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        File out = new File("/home/hatch/workspace/fd2_x86/analysis/decompile-save4-2026-12-03.txt");
        FileWriter w = new FileWriter(out);
        FunctionManager fm = currentProgram.getFunctionManager();
        for (String t : targets) {
            Address addr = currentProgram.getAddressFactory().getDefaultAddressSpace().getAddress(t);
            Function f = fm.getFunctionAt(addr);
            w.write("########## target " + t + " function=" + (f == null ? "null" : f.getName()) + " body=");
            if (f == null) { w.write("NOT-FOUND\n\n"); continue; }
            w.write(f.getBody().toString() + " ##########\n\n");
            DecompileResults res = decomp.decompileFunction(f, 60, ConsoleTaskMonitor.DUMMY);
            w.write(res.getDecompiledFunction() == null ? "DECOMPILE FAILED\n\n" : res.getDecompiledFunction().getC() + "\n\n");
        }
        w.close();
        decomp.dispose();
        println("wrote " + out);
    }
}
