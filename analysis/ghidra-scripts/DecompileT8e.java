import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;

import java.io.BufferedReader;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.List;

// T8 round 5: dump the full disassembly of all 710 Dec-2 functions
// (all bodies) for offline grep of byte+0x1f / +0x25 / +0x26 / +5 writes.
public class DecompileT8e extends GhidraScript {
    private static final String FUNLIST = "/home/hatch/workspace/fd2_x86/analysis/ghidra-functions-2026-12-02.txt";
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/listing-full-t8-2026-12-05.txt";

    @Override
    public void run() throws Exception {
        FunctionManager fm = currentProgram.getFunctionManager();
        Listing listing = currentProgram.getListing();
        List<Long> addrs = new ArrayList<Long>();
        try (BufferedReader br = new BufferedReader(new FileReader(FUNLIST))) {
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty() || line.startsWith("#")) continue;
                String tok = line.split("\\s+")[0];
                try { addrs.add(Long.parseLong(tok, 16)); } catch (NumberFormatException e) {}
            }
        }
        int total = 0;
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            for (long t : addrs) {
                Address a = toAddr(t);
                Function f = fm.getFunctionAt(a);
                if (f == null) {
                    w.println("; NO FUNCTION at 0x" + Long.toHexString(t));
                    continue;
                }
                w.println("===== " + f.getName() + " =====");
                InstructionIterator it = listing.getInstructions(f.getBody(), true);
                while (it.hasNext()) {
                    Instruction ins = it.next();
                    w.println(ins.getAddress() + "  " + ins.toString());
                    total++;
                }
            }
            w.println("; total instructions: " + total);
        }
        println("DecompileT8e: ALL DONE, " + total + " instructions");
    }
}
