import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.data.DataType;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.util.task.ConsoleTaskMonitor;

import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.List;

// Post-analysis dump: functions, defined strings, memory blocks,
// entry-point disassembly + decompilation, and xrefs to key targets.
// Writes into ~/workspace/fd2_x86/analysis/ (absolute paths).
public class DumpFD2 extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/";

    @Override
    public void run() throws Exception {
        Listing listing = currentProgram.getListing();

        // --- memory blocks ---
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT + "ghidra-blocks-2026-12-02.txt"))) {
            w.println("program=" + currentProgram.getName());
            w.println("language=" + currentProgram.getLanguageID() + " compiler=" + currentProgram.getCompilerSpec().getCompilerSpecID());
            w.println("imageBase=" + currentProgram.getImageBase());
            for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
                w.println("block name=" + b.getName() + " start=" + b.getStart() + " end=" + b.getEnd()
                        + " size=" + b.getSize() + " r=" + b.isRead() + " w=" + b.isWrite() + " x=" + b.isExecute()
                        + " initialized=" + b.isInitialized());
            }
            w.println("functionCount=" + currentProgram.getFunctionManager().getFunctionCount());
        }

        // --- functions ---
        List<Function> funcs = new ArrayList<>();
        FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
        while (it.hasNext()) {
            funcs.add(it.next());
        }
        println("DumpFD2: function count=" + funcs.size());
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT + "ghidra-functions-2026-12-02.txt"))) {
            w.println("# addr name body_min body_max body_size_bytes signature");
            for (Function f : funcs) {
                w.println(f.getEntryPoint() + " " + f.getName() + " " + f.getBody().getMinAddress()
                        + " " + f.getBody().getMaxAddress() + " " + f.getBody().getNumAddresses()
                        + " " + f.getSignature());
            }
        }

        // --- defined strings (string / unicode data created by analyzers) ---
        int nStr = 0;
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT + "ghidra-strings-2026-12-02.txt"))) {
            w.println("# addr type value");
            DataIterator dit = listing.getDefinedData(true);
            while (dit.hasNext()) {
                Data d = dit.next();
                DataType dt = d.getDataType();
                String tn = dt.getName();
                if (tn.equals("string") || tn.equals("unicode") || tn.equals("char") || tn.equals("wchar")) {
                    Object v = d.getValue();
                    if (v == null) {
                        continue;
                    }
                    String s = String.valueOf(v).replace("\n", "\\n").replace("\r", "\\r");
                    if (s.length() < 4) {
                        continue;
                    }
                    w.println(d.getAddress() + " " + tn + " " + s);
                    nStr++;
                }
            }
        }
        println("DumpFD2: defined string count=" + nStr);

        // --- entry disassembly + decompile ---
        Address entry = toAddr(0x3ccb4);
        Function entryFn = currentProgram.getFunctionManager().getFunctionAt(entry);
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT + "ghidra-entry-2026-12-02.txt"))) {
            w.println("entry_ghidra_addr=" + entry + " (LE EIP 0x2ccb4 obj1-relative; file 0x62cc8)");
            w.println("entry_function=" + (entryFn == null ? "NONE" : entryFn.getName() + " body=" + entryFn.getBody()));
            w.println("--- instructions at entry (first 120) ---");
            InstructionIterator iit = listing.getInstructions(entry, true);
            int n = 0;
            while (iit.hasNext() && n < 120) {
                Instruction ins = iit.next();
                w.println(ins.getAddress() + "  " + ins.toString());
                n++;
            }
            w.println("--- decompile of entry function ---");
            if (entryFn != null) {
                String c = decompileOne(entryFn);
                w.println(c == null ? "DECOMPILE_FAILED" : c);
            }
        }

        // --- decompile a few specific linear addresses (old-clue call targets), if functions exist ---
        long[] targets = {0x460eaL, 0x4609bL, 0x4612dL};
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT + "ghidra-targets-2026-12-02.txt"))) {
            for (long t : targets) {
                Address a = toAddr(t);
                Function f = currentProgram.getFunctionManager().getFunctionAt(a);
                w.println("=== target " + a + " function=" + (f == null ? "NONE" : f.getName() + " body=" + f.getBody()) + " ===");
                InstructionIterator iit = listing.getInstructions(a, true);
                int n = 0;
                while (iit.hasNext() && n < 60) {
                    Instruction ins = iit.next();
                    w.println(ins.getAddress() + "  " + ins.toString());
                    n++;
                }
                if (f != null) {
                    String c = decompileOne(f);
                    w.println("--- decompile ---");
                    w.println(c == null ? "DECOMPILE_FAILED" : c);
                }
            }
        }

        // --- xrefs into the entry function and into the banner string (0x3ccb6) ---
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT + "ghidra-xrefs-entry-2026-12-02.txt"))) {
            for (long t : new long[]{0x3ccb4L, 0x3ccb6L, 0x460eaL, 0x4609bL, 0x4612dL}) {
                Address a = toAddr(t);
                w.println("=== xrefs to " + a + " ===");
                for (ghidra.program.model.symbol.Reference r : currentProgram.getReferenceManager().getReferencesTo(a)) {
                    w.println("  from " + r.getFromAddress() + " type=" + r.getReferenceType());
                }
            }
        }
        println("DumpFD2: done");
    }

    private String decompileOne(Function f) {
        try {
            DecompInterface decomp = new DecompInterface();
            decomp.openProgram(currentProgram);
            DecompileResults res = decomp.decompileFunction(f, 60, new ConsoleTaskMonitor());
            if (res == null || res.getDecompiledFunction() == null) {
                return null;
            }
            return res.getDecompiledFunction().getC();
        } catch (Exception e) {
            return "DECOMPILE_EXCEPTION: " + e;
        }
    }
}
