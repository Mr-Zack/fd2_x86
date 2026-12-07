import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.BufferedReader;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

// T8 round 2: recreate the Dec-2 function set (710 addrs from
// ghidra-functions-2026-12-02.txt) by forced disassembly + createFunction,
// then decompile the T8 targets and dump xrefs.
public class DecompileT8b extends GhidraScript {
    private static final String FUNLIST = "/home/hatch/workspace/fd2_x86/analysis/ghidra-functions-2026-12-02.txt";
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t8b-2026-12-05.txt";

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
        println("DecompileT8b: " + addrs.size() + " function addrs from Dec-2 list");
        int created = 0, existed = 0, failed = 0;
        for (long t : addrs) {
            Address a = toAddr(t);
            Function f = fm.getFunctionAt(a);
            if (f != null) { existed++; continue; }
            try {
                disassemble(a);
                f = fm.getFunctionAt(a);
                if (f == null) {
                    createFunction(a, "FUN_" + String.format("%08x", t));
                    f = fm.getFunctionAt(a);
                }
                if (f != null) created++; else failed++;
            } catch (Exception e) {
                failed++;
            }
        }
        println("DecompileT8b: functions existed=" + existed + " created=" + created + " failed=" + failed);
        long[] targets = {
            0x117e7L, 0x18890L, 0x13512L, 0x13536L, 0x1a30bL,
            0x115b6L, 0x16f55L, 0x17aedL, 0x12d7bL,
        };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = fm.getFunctionAt(a);
                w.println("########## target 0x" + Long.toHexString(t) + " function=" +
                        (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ##########");
                if (f != null) {
                    w.println("--- decompile ---");
                    String c = decompileOne(f);
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                }
                w.println();
                w.flush();
                println("DecompileT8b: done 0x" + Long.toHexString(t));
            }
            w.println("########## CALL targets inside FUN_000117e7 ##########");
            Function f117e7 = fm.getFunctionAt(toAddr(0x117e7L));
            if (f117e7 != null) {
                InstructionIterator it = listing.getInstructions(f117e7.getBody(), true);
                Set<String> seen = new HashSet<String>();
                while (it.hasNext()) {
                    Instruction ins = it.next();
                    String s = ins.toString();
                    if (s.contains("CALL") && seen.add(s)) {
                        w.println(ins.getAddress() + "  " + s);
                    }
                }
            }
            w.println();
            w.println("########## xrefs to _DAT_00003a45 (unit table ptr) ##########");
            Address u = toAddr(0x3a45L);
            ReferenceIterator ri = currentProgram.getReferenceManager().getReferencesTo(u);
            int n = 0;
            while (ri.hasNext() && n < 500) {
                Reference r = ri.next();
                Function cf = fm.getFunctionContaining(r.getFromAddress());
                w.println(r.getFromAddress() + " in " + (cf == null ? "?" : cf.getName()) +
                        " type=" + r.getReferenceType());
                n++;
            }
            w.println("total xrefs to 0x3a45: " + n);
            w.flush();
        }
        println("DecompileT8b: ALL DONE");
    }
}
